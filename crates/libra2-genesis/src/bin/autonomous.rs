// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Genesis 0.2.1 isolated software agents. No signing RPC.
#![forbid(unsafe_code)]
use anyhow::{bail, ensure, Context, Result};
use ed25519_dalek::{Keypair, Signer};
use fs2::FileExt;
use genesis_v2::{
    digest,
    lab::{autonomy::*, keypair},
    Charter, Identity, Key, Profile, Status,
};
use libra2_cached_packages::head_release_bundle;
use libra2_crypto::{ed25519::Ed25519PrivateKey, hash::CryptoHash, PrivateKey};
use libra2_genesis::builder::Builder;
use libra2_keygen::KeyGen;
use libra2_rest_client::{libra2_api_types::TransactionData, Client};
use libra2_types::{
    account_address::{from_public_key, AccountAddress},
    chain_id::ChainId,
    epoch_change::EpochChangeProof,
    state_store::state_key::StateKey,
    transaction::{EntryFunction, ExecutionStatus, RawTransaction, SignedTransaction},
    trusted_state::TrustedState,
    waypoint::Waypoint,
};
use move_core_types::{identifier::Identifier, language_storage::ModuleId};
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::{
    fs::{self, File},
    io::Write,
    net::SocketAddr,
    num::NonZeroUsize,
    path::{Path, PathBuf},
    thread::sleep,
    time::{Duration, Instant},
};
use tokio::runtime::Runtime;
const BOOK: &str = "0x1::genesis_v2::Profile";
#[path = "support/inspect.rs"]
mod inspect;
#[path = "support/live.rs"]
mod live;

fn save(p: impl AsRef<Path>, data: &[u8]) -> Result<()> {
    let p = p.as_ref();
    let tmp = p.with_extension("partial");
    let mut f = File::create(&tmp)?;
    f.write_all(data)?;
    f.sync_all()?;
    fs::rename(tmp, p)?;
    File::open(p.parent().unwrap())?.sync_all()?;
    Ok(())
}
fn read<T: serde::de::DeserializeOwned>(p: impl AsRef<Path>) -> Result<T> {
    Ok(serde_json::from_slice(&fs::read(p)?)?)
}
fn put(p: impl AsRef<Path>, v: &impl Serialize) -> Result<()> {
    save(p, &serde_json::to_vec(v)?)
}
fn pause(ms: u64) {
    sleep(Duration::from_millis(ms))
}
struct Keys {
    buy: Keypair,
    work: Keypair,
    gas: Ed25519PrivateKey,
}
impl Keys {
    fn provision(dir: &Path) -> Result<()> {
        ensure!(!dir.join("keys").exists(), "refuse to replace");
        let k = Self {
            buy: keypair(),
            work: keypair(),
            gas: KeyGen::from_os_rng().generate_ed25519_private_key(),
        };
        let mut bytes = k.buy.to_bytes().to_vec();
        bytes.extend(k.work.to_bytes());
        bytes.extend(k.gas.to_bytes());
        save(dir.join("keys"), &bytes)?;
        put(dir.join("public.json"), &k.identity())
    }

    fn load(dir: &Path) -> Result<Self> {
        let b = fs::read(dir.join("keys"))?;
        ensure!(b.len() == 160, "key continuity");
        Ok(Self {
            buy: Keypair::from_bytes(&b[..64])?,
            work: Keypair::from_bytes(&b[64..128])?,
            gas: Ed25519PrivateKey::try_from(&b[128..])?,
        })
    }

    fn identity(&self) -> Identity {
        Identity {
            roles: [
                self.buy.public.to_bytes(),
                self.work.public.to_bytes(),
                from_public_key(&self.gas.public_key()).into_bytes(),
            ],
            generation: 0,
            until: 64,
            measurement: policy(),
            status: Status::Active,
        }
    }
}
#[derive(Serialize, Deserialize)]
struct Config {
    anchor: Anchor,
    charter: Charter,
    api: SocketAddr,
    backup: SocketAddr,
}
fn setup(d: &Path) -> Result<()> {
    let dir = d.join("nodes");
    fs::create_dir(&dir)?;
    let nonce = || keypair().public.to_bytes();
    let roles = (0..3)
        .map(|a| read(d.join(format!("agent{a}.json"))))
        .collect::<Result<Vec<Identity>>>()?;
    let c = Charter {
        policy: policy(),
        nonce: nonce(),
        issuer: [0; 32],
        gate: [0; 32],
        founders: roles.try_into().unwrap(),
        seats: [[0; 32]; 7],
        lab: true,
        max_orders: 8,
    };
    let address = AccountAddress::new(c.founders[0].roles[2]);
    let (root, genesis, pin, configs) = Builder::new(&dir, head_release_bundle().clone())?
        .with_num_validators(NonZeroUsize::new(7).unwrap())
        .with_agent_market(c, address)
        .build(rand::rngs::OsRng)?;
    drop(root);
    let c: Charter = bcs::from_bytes(&fs::read(dir.join("charter.bcs"))?)?;
    let anchor = Anchor {
        chain: 4,
        genesis: digest(&genesis),
        waypoint: pin.to_string(),
        unique: c.nonce,
        policy: policy(),
        charter: digest(&c),
    };
    let endpoints = configs
        .iter()
        .map(|v| v.config.override_config().api.address)
        .collect::<Vec<_>>();
    put(d.join("api.json"), &endpoints)?;
    let config = configs[0].config.override_config();
    let cfg = Config {
        anchor,
        charter: c,
        api: config.api.address,
        backup: config.storage.backup_service_address,
    };
    put(d.join("deployment.json"), &cfg)?;
    println!("deployment {} {}", hex::encode(cfg.anchor.id()), pin);
    Ok(())
}
fn config(d: &Path) -> Result<Config> {
    let c: Config = read(d.join("deployment.json"))?;
    c.anchor.check(&c.charter)?;
    ensure!(
        c.api.ip().is_loopback() && c.backup.ip().is_loopback(),
        "local only"
    );
    Ok(c)
}
fn epoch(rt: &Runtime, client: &Client, c: &Config, dir: &Path) -> Result<(Market, u64, u64)> {
    let pin: Waypoint = c.anchor.waypoint.parse()?;
    let resp =
        rt.block_on(client.get_account_resource_bcs::<Profile>(AccountAddress::ONE, BOOK))?;
    ensure!(
        resp.state().chain_id == c.anchor.chain && resp.state().version > 1,
        "chain"
    );
    let ver = resp.state().version;
    let p = resp.into_inner();
    let m = Market::decode(&p)?;
    ensure!(
        m.charter == c.charter
            && if m.rev == 0 {
                m == Market::genesis(c.charter.clone(), false)?
            } else {
                m.anchor.as_ref() == Some(&c.anchor)
            },
        "anchor mismatch"
    );
    let g = live::certificate(c.backup, 0)?.1;
    let first = live::certificate(c.backup, 1)?.1;
    let (_, head) = live::certificate(c.backup, ver)?;
    live::verify_chain(pin, &g, &first, &head)?;
    let path = dir.join("checkpoint.bcs");
    let prev = if path.exists() {
        bcs::from_bytes::<TrustedState>(&fs::read(&path)?)?
    } else {
        TrustedState::from_epoch_waypoint(pin)
    };
    let advanced = prev
        .verify_and_ratchet_inner(
            &head,
            &EpochChangeProof::new(vec![g.clone(), first.clone()], false),
        )?
        .new_state()
        .unwrap_or(prev);
    ensure!(
        advanced.version() == head.ledger_info().version(),
        "incomplete epoch"
    );
    let mut tx_version = 0;
    if m.rev > 0 {
        let a = m.last as usize;
        let address = AccountAddress::new(c.charter.founders[a].roles[2]);
        let seq = m.sequence[a].checked_sub(1).context("sequence")?;
        let locator = dir
            .parent()
            .unwrap()
            .join(format!("public/tx-{}-{a}.json", m.rev - 1));
        let hash: String = read(locator)?;
        let TransactionData::OnChain(r) = rt
            .block_on(
                client.get_transaction_by_hash_bcs(libra2_crypto::HashValue::from_hex(
                    hash.trim_start_matches("0x"),
                )?),
            )?
            .into_inner()
        else {
            bail!("pending")
        };
        let libra2_types::transaction::Transaction::UserTransaction(user) = &r.transaction else {
            bail!("not user")
        };
        ensure!(
            user.sender() == address && user.sequence_number() == seq,
            "receipt identity"
        );
        let (proof, h) = live::certificate(c.backup, r.version)?;
        live::verify_chain(pin, &g, &first, &h)?;
        proof.verify(h.ledger_info(), r.version)?;
        let info = proof.transaction_info();
        ensure!(
            info.status() == &ExecutionStatus::Success
                && info.transaction_hash() == r.transaction.hash()
                && info.state_change_hash() == r.changes.hash()
                && r.version <= ver,
            "bad receipt"
        );
        let key = StateKey::resource(&AccountAddress::ONE, &BOOK.parse()?)?;
        let raw = r
            .changes
            .get_write_op(&key)
            .context("missing write")?
            .as_state_value_opt()
            .context("deleted")?;
        ensure!(raw.bytes() == &bcs::to_bytes(&p)?, "unproved state");
        tx_version = r.version;
    }
    let high = dir.join("revision.json");
    if high.exists() {
        let (old, hash): (u64, Key) = read(&high)?;
        ensure!(
            m.rev > old || (m.rev == old && hash == digest(&m)),
            "rollback"
        );
    }
    put(high, &(m.rev, digest(&m)))?;
    save(path, &bcs::to_bytes(&advanced)?)?;
    Ok((m, head.ledger_info().timestamp_usecs(), tx_version))
}
fn wrap(
    k: &Keys,
    m: &Market,
    r: &Signed,
    args: Vec<Vec<u8>>,
    now: u64,
) -> Result<SignedTransaction> {
    let call = EntryFunction::new(
        ModuleId::new(AccountAddress::ONE, Identifier::new("genesis_v2")?),
        Identifier::new("step")?,
        vec![],
        args,
    );
    let tx = RawTransaction::new_entry_function(
        from_public_key(&k.gas.public_key()),
        m.sequence[r.intent.actor as usize],
        call,
        200000,
        100,
        now / 1_000_000 + 120,
        ChainId::test(),
    );
    Ok(tx.sign(&k.gas, k.gas.public_key())?.into_inner())
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Goal {
    service: u8,
    artifact: Vec<u8>,
    expected: Key,
    size: u64,
    budget: u64,
    local_cost: u64,
}
fn choose(m: &Market, actor: u8, g: &Goal, now: u64) -> Result<Option<Action>> {
    ensure!(
        (1..=512).contains(&g.artifact.len()) && (1..=512).contains(&g.size),
        "input bound"
    );
    if let Some(o) = m.active() {
        let job = o.terms.id(m.network()?);
        if now >= o.terms.deadline {
            return Ok(Some(Action::Expire(job)));
        }
        if o.terms.seller != actor {
            return Ok(None);
        }
        if o.phase == Phase::Reserved {
            return Ok(Some(Action::Claim(job)));
        }
        return Ok(Some(Action::Deliver(job, o.terms.result())));
    }
    if g.budget < PRICE
        || g.local_cost <= PRICE
        || m.cash[actor as usize] < PRICE
        || m.orders.iter().any(|o| o.terms.buyer == actor)
    {
        return Ok(None);
    }
    Ok(provider(g.service).filter(|s| *s != actor).map(|seller| {
        Action::Reserve(Terms {
            buyer: actor,
            seller,
            service: g.service,
            price: PRICE,
            artifact: g.artifact.clone(),
            expected: g.expected,
            size: g.size,
            deadline: now + TTL,
        })
    }))
}
fn durable(dir: &Path, label: &str, value: &impl Serialize) -> Result<()> {
    let p = dir.join(label);
    let b = serde_json::to_vec(value)?;
    if p.exists() {
        ensure!(fs::read(&p)? == b, "conflicting durable effect");
        return Ok(());
    }
    save(p, &b)?;
    println!("{label}");
    Ok(())
}
fn consume(dir: &Path, m: &Market, actor: u8, version: u64) -> Result<()> {
    for o in &m.orders {
        let id = hex::encode(o.terms.id(m.network()?));
        if o.terms.buyer == actor && matches!(o.phase, Phase::Paid(_) | Phase::Refunded) {
            let name = match o.phase {
                Phase::Paid(true) => "catalog",
                Phase::Paid(false) => "quarantine",
                _ => "abstain",
            };
            let path = dir.join(format!("{name}-{id}.json"));
            if !path.exists() {
                let receipt = json!({"operation":id,"ticket":o,"observed_version":version,"revision":m.rev,"effect":name,"deployment":m.network()?});
                put(path, &receipt)?;
                println!("consumed {name} {id}");
            }
        }
    }
    Ok(())
}

fn point(d: &Path, name: &str) -> Result<()> {
    let p = d.join(format!("stage-{name}"));
    if !p.exists() {
        save(p, b"1")?;
        pause(340);
    }
    Ok(())
}
fn agent(d: &Path, id: u8, mode: &str) -> Result<()> {
    ensure!(id < 3, "principal");
    let lock = File::create(d.join("lock"))?;
    lock.try_lock_exclusive().context("duplicate signer")?;
    let k = Keys::load(d)?;
    let c = config(d)?;
    ensure!(
        k.identity() == c.charter.founders[id as usize],
        "foreign identity"
    );
    let public = d.parent().unwrap().join("public");
    let rt = Runtime::new()?;
    let client = Client::new(format!("http://{}", c.api).parse()?);
    let g: Goal = read(d.join("goal.json"))?;
    if g.local_cost <= PRICE || g.budget < PRICE || provider(g.service).is_none() {
        let local = if g.local_cost <= g.budget && g.local_cost <= PRICE && g.artifact.len() <= 512
        {
            use sha2::{Digest, Sha256};
            Some(
                Key::from(Sha256::digest(&g.artifact)) == g.expected
                    && g.size == g.artifact.len() as u64,
            )
        } else {
            None
        };
        durable(
            d,
            "control.json",
            &json!({"deployment":c.anchor.id(),"input":digest(&g.artifact),"decision":match local{Some(true)=>"local_accept",Some(false)=>"local_quarantine",None=>"abstain"}}),
        )?;
    }
    let mut last = None;
    let started = Instant::now();
    loop {
        ensure!(
            started.elapsed() < Duration::from_secs(220),
            "operator timeout"
        );
        pause(170);
        let (m, now, version) = match epoch(&rt, &client, &c, d) {
            Ok(v) => v,
            Err(e) => {
                eprintln!("halt: {e}");
                pause(400);
                continue;
            },
        };
        if last != Some(m.rev) {
            println!(
                "observed {} version {} chain_us {} cash {:?} retained {:?} escrow {}",
                m.rev,
                version,
                now,
                m.cash,
                m.retained,
                m.profile()?.escrow
            );
            put(d.join("observed.json"), &m)?;
            last = Some(m.rev);
            if m.orders
                .iter()
                .any(|o| matches!(o.phase, Phase::Paid(_)) && o.terms.buyer == id)
            {
                point(d, "settled")?
            }
            consume(d, &m, id, version)?;
        }
        for t in &m.orders {
            if matches!(t.phase, Phase::Paid(_) | Phase::Refunded)
                && (t.terms.buyer == id || t.terms.seller == id)
            {
                durable(
                    d,
                    &format!("terminal-{}.json", hex::encode(t.terms.id(m.network()?))),
                    t,
                )?;
            }
        }
        let slot = d.join(format!("pending-{}.bcs", m.rev));
        if m.rev == 0 {
            let intent = m.intent(0, Action::Activate(c.anchor.clone()))?;
            let signature = k.buy.sign(&intent.message()).to_bytes().to_vec();
            durable(&public, &format!("activation-{id}.json"), &signature)?;
        }
        if m.rev == 1 && mode == "pair" && !d.join("pair-ready").exists() {
            continue;
        }
        if m.rev == 1 && mode == "reject" && id == 1 && !d.join("provider-denial").exists() {
            if !d.join("pair-ready").exists() {
                continue;
            }
            let foreign: Signed = read(d.join("foreign.json"))?;
            ensure!(now < foreign.intent.until, "stale test");
            genesis_v2::verify(
                &m.charter.founders[0].roles[0],
                &foreign.intent.message(),
                &foreign.signatures[0],
            )?;
            ensure!(
                m.authenticate(&foreign).unwrap_err().to_string() == "deployment",
                "foreign work"
            );
            ensure!(
                m.active().is_none() && m.cash == [300, 0, 0],
                "unauthorized order"
            );
            println!("provider rejected live foreign request before issuing work");
            save(d.join("provider-denial"), b"deployment")?;
        }
        if m.rev == 1 && mode == "reject" && id == 0 && !d.join("foreign-ok").exists() {
            if !d.join("pair-ready").exists() {
                continue;
            }
            let foreign: Signed = read(d.join("foreign.json"))?;
            let a: SignedTransaction = bcs::from_bytes(&fs::read(d.join("foreign.bcs"))?)?;
            a.verify_signature()?;
            ensure!(
                now < foreign.intent.until && a.expiration_timestamp_secs() > now / 1_000_000,
                "foreign control expired"
            );
            println!(
                "fresh foreign request: now={now} expiry={}",
                foreign.intent.until
            );
            let libra2_types::transaction::TransactionPayload::EntryFunction(call) = a.payload()
            else {
                bail!("entry")
            };
            ensure!(
                bcs::from_bytes::<Vec<u8>>(&call.args()[1])? == bcs::to_bytes(&foreign)?,
                "foreign request"
            );
            genesis_v2::verify(
                &k.buy.public.to_bytes(),
                &foreign.intent.message(),
                &foreign.signatures[0],
            )?;
            ensure!(
                m.authenticate(&foreign).unwrap_err().to_string() == "deployment",
                "provider mismatch"
            );
            ensure!(
                validate(&m.profile()?, a.sender().into_bytes(), call.args(), now)
                    .unwrap_err()
                    .to_string()
                    == "deployment",
                "vm reason"
            );
            let err = rt
                .block_on(client.submit_bcs(&a))
                .err()
                .context("cross deployment accepted")?;
            ensure!(
                err.to_string().contains("INVALID_SIGNATURE")
                    || err.to_string().to_lowercase().contains("signature"),
                "wrong denial {err}"
            );
            let (after, _, _) = epoch(&rt, &client, &c, d)?;
            ensure!(after == m, "foreign effect");
            println!("foreign signer valid, provider and VM rejected deployment, direct submission refused unchanged revision 1: {err}");
            save(d.join("foreign-ok"), b"deployment")?;
        }
        if mode == "observe" {
            continue;
        }
        let tx: SignedTransaction = if slot.exists() {
            let t: SignedTransaction = bcs::from_bytes(&fs::read(&slot)?)?;
            t.verify_signature()?;
            let libra2_types::transaction::TransactionPayload::EntryFunction(call) = t.payload()
            else {
                bail!("retry")
            };
            if validate(&m.profile()?, t.sender().into_bytes(), call.args(), now).is_err() {
                if !m.active().is_some_and(|o| now >= o.terms.deadline) {
                    continue;
                }
                fs::rename(&slot, slot.with_extension("expired"))?;
                continue;
            }
            t
        } else {
            let r = if m.rev == 0 {
                if id != 0 || !(0..3).all(|n| public.join(format!("activation-{n}.json")).exists())
                {
                    continue;
                }
                Signed {
                    intent: m.intent(0, Action::Activate(c.anchor.clone()))?,
                    signatures: (0..3)
                        .map(|n| read(public.join(format!("activation-{n}.json"))))
                        .collect::<Result<_>>()?,
                }
            } else {
                let Some(mut act) = choose(&m, id, &g, now)? else {
                    continue;
                };
                if let Action::Expire(_) = act {
                    if id != 0 && now < m.active().unwrap().terms.deadline + id as u64 * 1_500_000 {
                        continue;
                    }
                }
                if let Action::Deliver(job, _) = act {
                    let order = m.active().unwrap();
                    let name = hex::encode(job);
                    let worker = d.parent().unwrap().join(format!("work{id}"));
                    durable(&worker, &format!("{name}.input"), &order.terms)?;
                    let result = worker.join(format!("{name}.result"));
                    if !result.exists() {
                        continue;
                    }
                    let (terms, pass): (Key, bool) = read(result)?;
                    ensure!(
                        terms == digest(&order.terms) && pass == order.terms.result(),
                        "wrong worker output"
                    );
                    durable(d, &format!("{name}.receipt"), &(job, terms, pass))?;
                    point(d, "result")?;
                    act = Action::Deliver(job, pass);
                }
                if matches!(act, Action::Claim(_)) {
                    point(d, "reserved")?
                }
                ensure!(choose(&m, id, &g, now)? == Some(act.clone()), "mandate");
                let intent = m.intent(id, act)?;
                let role = if intent.role == 1 { &k.work } else { &k.buy };
                let sig = role.sign(&intent.message()).to_bytes().to_vec();
                Signed {
                    intent,
                    signatures: vec![sig],
                }
            };
            let post = m.next(&r, now)?;
            let args = post.args(&r)?;
            validate(&m.profile()?, k.identity().roles[2], &args, now)?;
            let tx = wrap(&k, &m, &r, args, now)?;
            put(d.join(format!("intent-{}.json", m.rev)), &r)?;
            save(&slot, &bcs::to_bytes(&tx)?)?;
            tx
        };
        let hash = tx.committed_hash().to_hex_literal();
        put(public.join(format!("tx-{}-{id}.json", m.rev)), &hash)?;
        let packet = d.join(format!("out-{}.bcs", m.rev));
        save(&packet, &bcs::to_bytes(&tx)?)?;
        pause(110);
        if rt
            .block_on(client.get_transaction_by_hash_bcs(tx.committed_hash()))
            .is_err()
        {
            match rt.block_on(client.submit_bcs(&tx)) {
                Ok(_) => println!("direct {} {hash}", m.rev),
                Err(e) => eprintln!("reconcile {} {e}", m.rev),
            }
        } else {
            println!("relayed {} {hash}", m.rev)
        }
        if m.active().is_some_and(|o| o.phase == Phase::Claimed) {
            point(d, "submitted")?
        }
        pause(260);
    }
}
fn worker(d: &Path) -> Result<()> {
    let file = File::create(d.join("lock"))?;
    file.try_lock_exclusive().context("duplicate worker")?;
    let start = Instant::now();
    while start.elapsed() < Duration::from_secs(240) {
        for entry in fs::read_dir(d)? {
            let p = entry?.path();
            if !p.extension().is_some_and(|s| s == "input") || p.with_extension("result").exists() {
                continue;
            }
            ensure!(p.is_file() && fs::metadata(&p)?.len() < 4096, "work bound");
            let t: Terms = read(&p)?;
            ensure!(
                (1..=512).contains(&t.artifact.len()) && provider(t.service) == Some(t.seller),
                "service"
            );
            let r = (digest(&t), t.result());
            durable(
                d,
                &format!("{}.result", p.file_stem().unwrap().to_str().unwrap()),
                &r,
            )?;
        }
        pause(80);
    }
    Ok(())
}
fn coordinator(d: &Path) -> Result<()> {
    let cfg = config(d)?;
    let client = Client::new(format!("http://{}", cfg.api).parse()?);
    let rt = Runtime::new()?;
    let start = Instant::now();
    let mut last = None;
    while start.elapsed() < Duration::from_secs(240) {
        if let Ok(resp) =
            rt.block_on(client.get_account_resource_bcs::<Profile>(AccountAddress::ONE, BOOK))
        {
            let p = resp.into_inner();
            let state = Market::decode(&p)?;
            if last != Some(p.rev) {
                println!("observed {}", p.rev);
                put(d.join("latest.json"), &state)?;
                last = Some(p.rev);
            }
            for a in 0..3 {
                let path = d.parent().unwrap().join(format!("s{a}/out-{}.bcs", p.rev));
                if path.exists() {
                    let t: SignedTransaction = bcs::from_bytes(&fs::read(path)?)?;
                    if rt.block_on(client.submit_bcs(&t)).is_ok() {
                        println!("forwarded {}", t.committed_hash().to_hex_literal());
                    }
                }
            }
        }
        pause(45);
    }
    Ok(())
}
fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().collect();
    let d = PathBuf::from(&args[2]);
    ensure!(d.is_absolute(), "absolute path");
    match args[1].as_str() {
        "control" => {
            let goal: Goal = read(d.join("goal.json"))?;
            ensure!((1..=512).contains(&goal.artifact.len()), "input");
            use sha2::{Digest, Sha256};
            let began = Instant::now();
            let correct = Key::from(Sha256::digest(&goal.artifact)) == goal.expected
                && goal.size == goal.artifact.len() as u64;
            let ns = began.elapsed().as_nanos();
            println!(
                "{}",
                json!({"direct_ns":ns,"bytes":goal.artifact.len(),"input":hex::encode(Sha256::digest(&goal.artifact)),"direct":correct,"no_trade":"abstain"})
            );
            Ok(())
        },
        "keys" => Keys::provision(&d),
        "setup" => setup(&d),
        "signer" => agent(&d, args[3].parse()?, &args[4]),
        "worker" => worker(&d),
        "coordinator" => coordinator(&d),
        "audit" => inspect::audit(&d, &args[3]),
        _ => bail!("unknown command"),
    }
}

#[cfg(test)]
#[path = "support/scenarios.rs"]
mod scenarios;
