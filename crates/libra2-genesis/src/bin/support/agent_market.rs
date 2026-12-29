// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

use anyhow::{bail, ensure, Context, Result};
use ed25519_dalek::Keypair;
use fs2::FileExt;
use genesis_v2::{
    digest,
    lab::{autonomy::Anchor, keypair},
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
#[path = "operator_audit.rs"]
mod inspect;
#[path = "live.rs"]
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
fn setup(d: &Path, experiment: Option<&str>, institution: bool) -> Result<()> {
    use libra2_types::on_chain_config::{AgentBftMode, ConsensusAlgorithmConfig, OnChainConsensusConfig, ProposerElectionType};
    let mode = experiment.map(|name| serde_json::from_value::<AgentBftMode>(serde_json::json!(name))).transpose()?;
    let dir = d.join("nodes");
    if institution {
        ensure!(dir.is_dir() && !dir.is_symlink(), "missing operator public manifests");
        for n in 0..7 {
            let seat = dir.join(n.to_string());
            ensure!(seat.is_dir() && !seat.is_symlink() && fs::read_dir(&seat)?.count() == 1);
            let public = seat.join("public-identity.yaml");
            ensure!(!public.is_symlink() && public.is_file() && public.metadata()?.len() <= 4096);
        }
    } else {
        fs::create_dir(&dir)?;
    }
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
        issuer: if mode.is_some() { additional[2].roles[2] } else { read::<Identity>(d.join("issuer.json"))?.roles[0] },
        gate: if mode.is_some() { additional[3].roles[2] } else { read::<Identity>(d.join("consumer.json"))?.roles[0] },
        founders: roles.try_into().unwrap(),
        seats: [[0; 32]; 7],
        lab: true,
        max_orders: 32,
    };
    let address = AccountAddress::new(c.founders[0].roles[2]);
    let builder = Builder::new(&dir, head_release_bundle().clone())?
        .with_num_validators(NonZeroUsize::new(7).unwrap());
    let builder = if institution {
        builder.with_institution_lab(c)
    } else {
        builder.with_agent_market(c, address)
    };
    let (root, genesis, pin, configs) = builder
        .with_init_genesis_config(mode.map(|policy| -> libra2_genesis::builder::InitGenesisConfigFn {
            std::sync::Arc::new(move |config| {
                let OnChainConsensusConfig::V4 { alg: ConsensusAlgorithmConfig::JolteonV2 { main, .. }, .. } = &mut config.consensus_config else {
                    panic!("Genesis X requires JolteonV2");
                };
                main.proposer_election_type = ProposerElectionType::AgentBftV1(policy);
                config.epoch_duration_secs = 45;
            })
        }))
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
// A receipt request binds the *same* snapshot and hint checked by the proof
// verifier. Never load the hint a second time to infer which hash was proved.
fn epoch(
    rt: &Runtime,
    client: &Client,
    c: &Config,
    dir: &Path,
    expected: Option<(u64, &str)>,
) -> Result<(Book, u64, u64)> {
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
    if let Some((revision, _)) = expected {
        ensure!(revision > 0 && revision == m.rev, "not the current revision");
    }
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
                .context("missing public directory")?
                .join(format!("public/tx-{}.json", m.rev)),
        )?;
        ensure!(a < 3, "payer");
        if let Some((_, requested)) = expected {
            ensure!(hash == requested, "unexpected receipt hint");
        }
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
            r.version > 0
                && r.transaction.hash().to_hex_literal() == hash
                && user.chain_id() == ChainId::test()
                && user.sender() == address
                && user.sequence_number() == seq,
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
    let (book, now, _) = epoch(rt, client, c, d, None)?;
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
    ensure!(args.len() >= 3, "agent market MODE DIRECTORY");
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
        "setup" => setup(d, None, false),
        "setup-org" => setup(d, Some("e2p1c1"), true),
        "setup-x" => setup(d, Some(args.get(3).context("explicit ABFT profile")?), false),
        "audit-unopened" => inspect::audit_unopened(d, args.get(3).context("pin")?),
        "audit" => inspect::audit(d, args.get(3).context("pin")?),
        "watch" | "submit" | "verify-receipt" => {
            let c = config(d, false)?;
            // ALink supplies independent pins. This mode never opens a payer
            // key. Only watch.lock and the two anti-rollback files are written.
            let expected = if args[1] == "verify-receipt" {
                ensure!(
                    args.len() == 7 && policy() == genesis_v2::lab::evolution::policy(),
                    "evolution verify-receipt /ABS/WATCH PIN WAYPOINT REVISION TX_HASH"
                );
                ensure!(
                    !d.join("keys").exists()
                        && network(&c)? == args[3]
                        && c.anchor.waypoint == args[4],
                    "expected a key-free watch directory and trusted deployment"
                );
                let revision = args[5].parse::<u64>()?;
                let tx_hash = args[6].as_str();
                ensure!(
                    (1..=256).contains(&revision)
                        && revision.to_string() == args[5]
                        && tx_hash.len() == 66
                        && tx_hash.starts_with("0x")
                        && tx_hash[2..].bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f')),
                    "invalid revision or transaction hash"
                );
                Some((revision, tx_hash))
            } else {
                None
            };
            let lock = File::create(d.join("watch.lock"))?;
            lock.try_lock_exclusive()?;
            let rt = Runtime::new()?;
            let client = Client::new(format!("http://{}", c.api).parse()?);
            if args[1] == "submit" {
                return submit(d, &rt, &client, &c);
            }
            let result = epoch(&rt, &client, &c, d, expected)?;
            if let Some((revision, tx_hash)) = expected {
                println!(
                    "{}",
                    json!({
                        "status": "VERIFIED_EXECUTION",
                        "tx_hash": tx_hash,
                        "revision": revision,
                        "native_pin": args[3],
                        "waypoint": c.anchor.waypoint,
                        "version": result.2.to_string(),
                        "chain_id": c.anchor.chain,
                    })
                );
            } else {
                println!("{}", serde_json::to_string(&result)?);
            }
            Ok(())
        },
        _ => bail!("mode"),
    }
}
