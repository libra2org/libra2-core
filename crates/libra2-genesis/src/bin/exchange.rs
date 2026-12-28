//! Genesis 0.7.0 isolated software agents. No signing RPC.
#![forbid(unsafe_code)]
use anyhow::{bail, ensure, Context, Result};
use ed25519_dalek::Keypair;
use fs2::FileExt;
use genesis_v2::{
    digest,
    lab::{autonomy::Anchor, exchange::*, keypair},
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
    transaction::{EntryFunction, ExecutionStatus, RawTransaction},
    trusted_state::TrustedState,
    waypoint::Waypoint,
};
use move_core_types::{identifier::Identifier, language_storage::ModuleId};
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::time::Duration;
use std::{
    fs::{self, File},
    io::Write,
    net::SocketAddr,
    num::NonZeroUsize,
    path::Path,
};
use tokio::runtime::Runtime;
const BOOK: &str = "0x1::genesis_v2::Profile";
#[allow(dead_code)]
#[path = "support/operator_audit.rs"]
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
            until: 1024,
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
    let additional = ["clock", "custody", "agent3", "agent4"]
        .iter()
        .map(|name| read::<Identity>(d.join(format!("{name}.json"))))
        .collect::<Result<Vec<_>>>()?;
    let admission = [
        additional[0].roles[0],
        additional[1].roles[0],
        additional[2].roles[0],
        additional[2].roles[1],
        additional[3].roles[0],
        additional[3].roles[1],
    ]
    .map(hex::encode);
    let mut roles = (0..3)
        .map(|a| read(d.join(format!("agent{a}.json"))))
        .collect::<Result<Vec<Identity>>>()?;
    roles[0].roles[1] = read::<Identity>(d.join("plant.json"))?.roles[0];
    let c = Charter {
        policy: policy(),
        nonce: hash("admission", &admission)?,
        issuer: read::<Identity>(d.join("issuer.json"))?.roles[0],
        gate: read::<Identity>(d.join("consumer.json"))?.roles[0],
        founders: roles.try_into().unwrap(),
        seats: [[0; 32]; 7],
        lab: true,
        max_orders: 32,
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
    put(d.join("pin.json"), &network(&cfg)?)?;
    println!("deployment {} {}", network(&cfg)?, pin);
    Ok(())
}
fn network(c: &Config) -> Result<String> {
    Ok(hex::encode(hash("deployment", &c.anchor)?))
}
fn config(d: &Path, _offline: bool) -> Result<Config> {
    let c: Config = read(d.join("deployment.json"))?;
    ensure!(
        c.anchor.policy == c.charter.policy
            && c.anchor.policy == policy()
            && c.anchor.charter == digest(&c.charter)
            && c.anchor.chain == 4
            && c.anchor.unique == c.charter.nonce
            && read::<String>(d.join("pin.json"))? == network(&c)?,
        "pinned configuration"
    );
    ensure!(
        c.api.ip().is_loopback() && c.backup.ip().is_loopback(),
        "local only"
    );
    Ok(c)
}
fn epoch(rt: &Runtime, client: &Client, c: &Config, dir: &Path) -> Result<(Book, u64, u64)> {
    let pin: Waypoint = c.anchor.waypoint.parse()?;
    let resp =
        rt.block_on(client.get_account_resource_bcs::<Profile>(AccountAddress::ONE, BOOK))?;
    ensure!(
        resp.state().chain_id == c.anchor.chain && resp.state().version > 1,
        "chain"
    );
    let ver = resp.state().version;
    let p = resp.into_inner();
    let m = Book::decode(&p)?;
    ensure!(
        m.charter == hex::encode(c.anchor.charter)
            && if m.rev == 0 {
                m == Book::genesis(&c.charter)?
            } else {
                m.deployment == network(c)?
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
        let (a, hash): (usize, String) = read(
            dir.parent()
                .unwrap()
                .join(format!("public/tx-{}.json", m.rev)),
        )?;
        ensure!(a < 3, "payer");
        let address = AccountAddress::new(c.charter.founders[a].roles[2]);
        let seq = m.sequence[a].checked_sub(1).context("sequence")?;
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
fn submit(d: &Path, rt: &Runtime, client: &Client, c: &Config) -> Result<()> {
    let (book, now, _) = epoch(rt, client, c, d)?;
    let k = Keys::load(d)?;
    let req: Packet = read(d.join("proposal.json"))?;
    let payer = req.2 as usize;
    ensure!(
        payer < 3
            && k.identity().roles[2] == c.charter.founders[payer].roles[2]
            && req.0 .0 == network(c)?,
        "payer or domain"
    );
    let next = book.next(&req, now)?;
    let args = next.args(&req)?;
    validate(&book.profile()?, k.identity().roles[2], &args, now)?;
    let raw = RawTransaction::new_entry_function(
        from_public_key(&k.gas.public_key()),
        book.sequence[payer],
        EntryFunction::new(
            ModuleId::new(AccountAddress::ONE, Identifier::new("genesis_v2")?),
            Identifier::new("step")?,
            vec![],
            args,
        ),
        200000,
        100,
        now / 1000000 + 120,
        ChainId::test(),
    );
    let tx = raw.sign(&k.gas, k.gas.public_key())?.into_inner();
    let txid = tx.committed_hash().to_hex_literal();
    let slot = d.join(format!("signed-{}.bcs", next.rev));
    if slot.exists() {
        bail!("outbox already exists");
    }
    save(slot, &bcs::to_bytes(&tx)?)?;
    put(d.join(format!("tx-{}.json", next.rev)), &(req.2, &txid))?;
    rt.block_on(client.submit_bcs(&tx))?;
    println!("{txid}");
    Ok(())
}
fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().collect();
    ensure!(args.len() >= 3, "exchange MODE DIRECTORY");
    let d = Path::new(&args[2]);
    ensure!(d.is_absolute(), "directory");
    match args[1].as_str() {
        "check" => {
            // Local controls use their own durable stores, with identical transition rules.
            let (b, p, now): (Book, Packet, u64) = read(d.join("check.json"))?;
            let next = b.next(&p, now)?;
            next.args(&p)?;
            println!("{}", serde_json::to_string(&next)?);
            Ok(())
        },
        "keys" => Keys::provision(d),
        "setup" => setup(d),
        "audit-unopened" => inspect::audit_unopened(d, args.get(3).context("pin")?),
        "audit" => inspect::audit(d, args.get(3).context("pin")?),
        "watch" | "submit" => {
            let lock = File::create(d.join("watch.lock"))?;
            lock.try_lock_exclusive()?;
            let c = config(d, false)?;
            let rt = Runtime::new()?;
            let client = Client::new(format!("http://{}", c.api).parse()?);
            if args[1] == "submit" {
                return submit(d, &rt, &client, &c);
            }
            println!("{}", serde_json::to_string(&epoch(&rt, &client, &c, d)?)?);
            Ok(())
        },
        _ => bail!("mode"),
    }
}
