// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Opt-in, foreground, local seven-validator laboratory.
#![forbid(unsafe_code)]
use anyhow::{anyhow, bail, ensure, Context, Result};
use genesis_v2::{lab, Charter, Profile, Request, State};
use libra2_cached_packages::head_release_bundle;
use libra2_crypto::{ed25519::Ed25519PrivateKey, PrivateKey};
use libra2_genesis::builder::Builder;
use libra2_keygen::KeyGen;
use libra2_rest_client::Client;
use libra2_types::{
    account_address::{from_public_key, AccountAddress},
    chain_id::ChainId,
    transaction::{EntryFunction, ExecutionStatus, RawTransaction},
    waypoint::Waypoint,
};
use move_core_types::{identifier::Identifier, language_storage::ModuleId};
use std::{
    cell::RefCell,
    fs::{self, File},
    io::Write,
    num::NonZeroUsize,
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};
use tokio::runtime::Runtime;

#[path = "support/commit.rs"]
mod commit;
#[path = "support/compat.rs"]
mod compat;
use libra2_rest_client::libra2_api_types::TransactionData;
const BOOK: &str = "0x1::genesis_v2::Profile";
struct Swarm {
    dir: PathBuf,
    node: PathBuf,
    children: Vec<Option<Child>>,
    clients: Vec<Client>,
    runtime: Runtime,
    relay: Ed25519PrivateKey,
    versions: Vec<(u64, u64)>,
    log: File,
    drill: bool,
    partition: bool,
    backup: std::net::SocketAddr,
    journal: PathBuf,
}
impl Drop for Swarm {
    fn drop(&mut self) {
        for i in 0..self.children.len() {
            self.stop(i);
        }
    }
}
impl Swarm {
    fn stop(&mut self, i: usize) {
        if let Some(mut child) = self.children[i].take() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }

    fn start(&mut self, i: usize) -> Result<()> {
        ensure!(self.children[i].is_none(), "already running");
        let folder = self.dir.join(i.to_string());
        let log = File::options()
            .create(true)
            .append(true)
            .open(folder.join("node.log"))?;
        self.children[i] = Some(
            Command::new(&self.node)
                .current_dir(&folder)
                .args(["-f", "node.yaml"])
                .env("LIBRA2_DISABLE_TELEMETRY", "1")
                .env("APTOS_DISABLE_TELEMETRY", "1")
                .env("RAYON_NUM_THREADS", "2")
                .env("TOKIO_WORKER_THREADS", "2")
                .stdout(log.try_clone()?)
                .stderr(log)
                .stdin(Stdio::null())
                .spawn()?,
        );
        Ok(())
    }

    fn wait(&mut self, i: usize, expected: &Profile) -> Result<()> {
        let start = Instant::now();
        while start.elapsed() < Duration::from_secs(180) {
            if let Some(code) = self.children[i].as_mut().context("offline")?.try_wait()? {
                bail!("validator {i} exited {code}, inspect isolated node log");
            }
            if let Ok(v) = self.runtime.block_on(
                self.clients[i].get_account_resource_bcs::<Profile>(AccountAddress::ONE, BOOK),
            ) {
                ensure!(v.state().chain_id == ChainId::test().id(), "chain");
                if v.inner().rev >= expected.rev && v.state().version > 0 {
                    ensure!(v.inner() == expected, "replica divergence");
                    return Ok(());
                }
            }
            std::thread::sleep(Duration::from_millis(400));
        }
        bail!("validator {i} catch-up timeout")
    }

    fn build(
        dir: &Path,
        c: &mut Charter,
        log: File,
        drill: bool,
        journal: PathBuf,
    ) -> Result<Self> {
        fs::create_dir(dir)?;
        let node = std::env::current_exe()?.with_file_name("libra2-node");
        ensure!(node.is_file(), "build libra2-node beside genesis-lab");
        let relay = KeyGen::from_os_rng().generate_ed25519_private_key();
        let address = from_public_key(&relay.public_key());
        let (root, genesis, waypoint, configs) = Builder::new(dir, head_release_bundle().clone())?
            .with_num_validators(NonZeroUsize::new(7).unwrap())
            .with_agent_market(c.clone(), address)
            .build(rand::rngs::OsRng)?;
        drop(root);
        *c = bcs::from_bytes(&fs::read(dir.join("charter.bcs"))?)?;
        fs::write(dir.join("waypoint.bcs"), bcs::to_bytes(&waypoint)?)?;
        fs::write(
            dir.join("trust.json"),
            serde_json::to_vec_pretty(&serde_json::json!({
                "genesis_sha256_bcs":hex::encode(genesis_v2::digest(&genesis)),
                "waypoint":waypoint.to_string(),"relay":address.to_hex_literal(),"seats":c.seats,
                "charter_sha256_bcs":hex::encode(genesis_v2::digest(c))
            }))?,
        )?;
        let clients = configs
            .iter()
            .map(|v| {
                let addr = v.config.override_config().api.address;
                assert!(addr.ip().is_loopback());
                Client::new(format!("http://{addr}").parse().unwrap())
            })
            .collect();
        let mut s = Self {
            node,
            dir: dir.into(),
            children: (0..7).map(|_| None).collect(),
            clients,
            runtime: tokio::runtime::Builder::new_multi_thread()
                .worker_threads(2)
                .enable_all()
                .build()?,
            relay,
            versions: vec![],
            log,
            drill,
            partition: false,
            backup: configs[0]
                .config
                .override_config()
                .storage
                .backup_service_address,
            journal,
        };
        let expected = Profile::new(address.into_bytes(), &State::genesis(c.clone(), false)?)?;
        for i in 0..7 {
            s.start(i)?;
        }
        for i in 0..7 {
            s.wait(i, &expected)?;
        }
        println!("verified initial profile on seven replicas, waypoint {waypoint}");
        Ok(s)
    }

    fn operator(&self, k: usize) -> Result<()> {
        fs::write(self.dir.join(format!("operator-{k}")), [])?;
        let t = Instant::now();
        while !self.dir.join(format!("ready-{k}")).is_file() {
            ensure!(
                t.elapsed() < Duration::from_secs(60),
                "waiting for local operator"
            );
            std::thread::sleep(Duration::from_millis(200));
        }
        Ok(())
    }

    fn observed(&self, i: usize) -> Result<Profile> {
        let t = Instant::now();
        loop {
            if let Ok(r) = self.runtime.block_on(
                self.clients[i].get_account_resource_bcs::<Profile>(AccountAddress::ONE, BOOK),
            ) {
                return Ok(r.into_inner());
            }
            ensure!(t.elapsed() < Duration::from_secs(60), "offline replica {i}");
            std::thread::sleep(Duration::from_millis(300));
        }
    }

    fn submit(&mut self, pre: &State, r: &Request, post: &State) -> Result<()> {
        let sender = from_public_key(&self.relay.public_key());
        let before = Profile::new(sender.into_bytes(), pre)?;
        let expected = Profile::new(sender.into_bytes(), post)?;
        let args = expected.args(r)?;
        before.validate(sender.into_bytes(), &args)?;
        let call = EntryFunction::new(
            ModuleId::new(AccountAddress::ONE, Identifier::new("genesis_v2")?),
            Identifier::new("step")?,
            vec![],
            args,
        );
        let expiry = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs() + 180;
        let tx = RawTransaction::new_entry_function(
            sender,
            pre.rev,
            call,
            200_000,
            100,
            expiry,
            ChainId::test(),
        )
        .sign(&self.relay, self.relay.public_key())?
        .into_inner();
        if self.partition && pre.rev == 1 {
            for i in 0..7 {
                self.wait(i, &before)?;
            }
            for i in 0..7 {
                self.stop(i);
            }
            self.operator(5)?;
            for i in 0..7 {
                ensure!(self.observed(i)? == before, "restart divergence");
            }
        }
        if self.partition && pre.rev == 2 {
            std::thread::sleep(Duration::from_secs(3));
            for i in 0..7 {
                let p = self.observed(i)?;
                ensure!(
                    if i < 5 { p == before } else { p.rev == 1 },
                    "5/2 isolation failed {i}"
                );
            }
            println!("5/2 split: five committed claim, two retained reserve");
            self.operator(4)?;
            for i in 0..7 {
                ensure!(self.observed(i)?.rev <= 2, "future state");
            }
            std::thread::sleep(Duration::from_secs(5));
            for i in [0, 4] {
                self.runtime.block_on(self.clients[i].submit_bcs(&tx))?;
            }
            std::thread::sleep(Duration::from_secs(12));
            for i in 0..7 {
                let p = self.observed(i)?;
                ensure!(p.rev <= 2 && p.escrow == 9, "payment finalized across 4/3");
            }
            println!("4/3 split: fresh payment {} submitted on both sides absent after 12s, escrow 9 on seven",tx.committed_hash().to_hex_literal());
            self.operator(7)?;
            for i in 0..7 {
                ensure!(self.observed(i)?.rev <= 2, "unexpected restart state");
            }
        }
        if self.drill {
            match pre.rev {
                0 => {
                    let transfer = EntryFunction::new(
                        ModuleId::new(AccountAddress::ONE, Identifier::new("libra2_account")?),
                        Identifier::new("transfer")?,
                        vec![],
                        vec![
                            AccountAddress::random().to_vec(),
                            9u64.to_le_bytes().to_vec(),
                        ],
                    );
                    let bad = RawTransaction::new_entry_function(
                        sender,
                        0,
                        transfer,
                        200000,
                        100,
                        expiry,
                        ChainId::test(),
                    )
                    .sign(&self.relay, self.relay.public_key())?
                    .into_inner();
                    let e = self
                        .runtime
                        .block_on(self.clients[0].submit_bcs(&bad))
                        .err()
                        .context("unscoped relay accepted")?;
                    ensure!(
                        e.to_string().to_lowercase().contains("signature")
                            || e.to_string().contains("INVALID_SIGNATURE"),
                        "unexpected denial: {e}"
                    );
                    ensure!(self.observed(0)? == before, "denial changed state");
                    println!("funded relay direct transfer blocked with unchanged market: {e}");
                },
                1 => self.stop(6),
                2 => self.stop(5),
                3 => {
                    self.stop(4);
                    std::thread::sleep(Duration::from_secs(5));
                    self.runtime.block_on(self.clients[0].submit_bcs(&tx))?;
                    std::thread::sleep(Duration::from_secs(10));
                    for i in 0..4 {
                        let got = self
                            .runtime
                            .block_on(
                                self.clients[i]
                                    .get_account_resource_bcs::<Profile>(AccountAddress::ONE, BOOK),
                            )?
                            .into_inner();
                        ensure!(got == before, "fresh transaction with only four");
                    }
                    println!("four available: marked request absent on four after 10s");
                    self.start(4)?;
                },
                4 => {
                    self.start(5)?;
                    self.start(6)?;
                },
                _ => {},
            }
        }
        let now = Instant::now();
        let client = &self.clients[0];
        // All retries use the identical signed bytes, sequence, expiry and hash.
        let mut sent = self.drill && pre.rev == 3;
        let mut last_failure = String::new();
        let receipt = loop {
            if !sent {
                match self.runtime.block_on(client.submit_bcs(&tx)) {
                    Ok(_) => sent = true,
                    Err(e) => last_failure = e.to_string(),
                }
            }
            if let Ok(reply) = self
                .runtime
                .block_on(client.get_transaction_by_hash_bcs(tx.committed_hash()))
            {
                match reply.into_inner() {
                    TransactionData::OnChain(r) => break r,
                    TransactionData::Pending(_) => sent = true,
                }
            }
            ensure!(
                now.elapsed() < Duration::from_secs(90),
                "unconfirmed transaction {}: {last_failure}",
                tx.committed_hash()
            );
            std::thread::sleep(Duration::from_millis(if sent { 100 } else { 700 }));
        };
        ensure!(
            receipt.info.status() == &ExecutionStatus::Success
                && receipt.info.transaction_hash() == tx.committed_hash(),
            "wrong receipt {:?}",
            receipt.info.status()
        );
        let got = loop {
            if let Ok(response) =
                self.runtime
                    .block_on(client.get_account_resource_at_version_bcs::<Profile>(
                        AccountAddress::ONE,
                        BOOK,
                        receipt.version,
                    ))
            {
                break response.into_inner();
            }
            ensure!(
                now.elapsed() < Duration::from_secs(120),
                "profile unavailable"
            );
            std::thread::sleep(Duration::from_millis(300));
        };
        ensure!(got == expected, "wrong post state");
        if matches!(r.intent.action, genesis_v2::Action::Claim { .. }) {
            let g = commit::certificate(self.backup, 0)?.1;
            let first = commit::certificate(self.backup, 1)?.1;
            let cert = commit::certificate(self.backup, receipt.version)?;
            let tmp = self.journal.join("committed.partial");
            fs::write(&tmp, bcs::to_bytes(&(g, first, cert, &receipt))?)?;
            fs::rename(tmp, self.journal.join("committed.bcs"))?;
        }
        self.versions.push((post.rev, receipt.version));
        writeln!(
            self.log,
            "{} {} {} {} {}",
            post.rev,
            receipt.version,
            receipt.info.gas_used(),
            now.elapsed().as_millis(),
            tx.committed_hash().to_hex_literal()
        )?;
        self.log.flush()?;
        if post.rev % 25 == 0 {
            println!("revision {} at version {}", post.rev, receipt.version);
        }
        Ok(())
    }

    fn finish(&mut self, s: &State) -> Result<()> {
        let p = Profile::new(from_public_key(&self.relay.public_key()).into_bytes(), s)?;
        if self.partition {
            let t = Instant::now();
            for i in 0..7 {
                while self.observed(i)? != p {
                    ensure!(t.elapsed() < Duration::from_secs(90), "catch-up failed");
                    std::thread::sleep(Duration::from_millis(300));
                }
            }
            self.operator(0)?;
            println!(
                "partition healed, seven replicas agree at revision {}",
                s.rev
            );
            return Ok(());
        }
        for i in 0..7 {
            if self.children[i].is_none() {
                self.start(i)?;
            }
            self.wait(i, &p)?;
        }
        for i in 0..7 {
            self.stop(i);
        }
        println!("seven final profiles agree at revision {}", s.rev);
        Ok(())
    }
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().collect();
    if args.len() == 4 && args[1] == "verify-claim" {
        let dir = Path::new(&args[2]);
        let journal = dir.join("journal");
        let pin: Waypoint = args[3].parse()?;
        let mut trust = None;
        let records = fs::read_to_string(dir.join("requests.jsonl"))?;
        for line in records.lines().rev() {
            let row: serde_json::Value = serde_json::from_str(line)?;
            if row["request"]["intent"]["action"].get("Claim").is_none() {
                continue;
            }
            let mut state: State =
                bcs::from_bytes(&hex::decode(row["state"].as_str().context("state")?)?)?;
            commit::guard(&journal, &state, &mut trust)?;
            ensure!(trust.context("trust")?.0 == pin, "different genesis");
            let job = state.pending.as_mut().context("job")?;
            job.seller = job.buyer;
            ensure!(
                commit::guard(&journal, &state, &mut trust).is_err(),
                "forged recipient"
            );
            let terminal: State = serde_json::from_slice(&fs::read(dir.join("final.json"))?)?;
            ensure!(
                commit::guard(&journal, &terminal, &mut trust).is_err(),
                "terminal claim"
            );
            println!(
                "Claim at revision {} verified. Wrong seller and terminal reuse rejected.",
                state.rev
            );
            return Ok(());
        }
        bail!("missing claim")
    }
    if args.len() == 4 && args[1] == "service" {
        let mut trust = None;
        let journal = Path::new(&args[2]);
        return lab::service_checked(
            Path::new(&args[2]),
            hex::decode(&args[3])?
                .try_into()
                .map_err(|_| anyhow!("key"))?,
            |s| commit::guard(journal, s, &mut trust),
        );
    }
    ensure!(
        args.len() == 5
            && matches!(
                args[1].as_str(),
                "run" | "drill" | "compat" | "partition" | "hold"
            ),
        "genesis-lab run|drill NEW_PUBLIC_DIR NEW_PRIVATE_DIR ORDERS"
    );
    let public = Path::new(&args[2]);
    let private = Path::new(&args[3]);
    ensure!(
        private.is_absolute() && !private.exists() && !public.exists(),
        "fresh directories required"
    );
    if args[1] == "compat" {
        return compat::run(public, private);
    }
    let swarm = RefCell::new(None::<Swarm>);
    lab::run_with(
        public,
        args[4].parse()?,
        |charter| {
            let log = File::create(public.join("versions.tsv"))?;
            *swarm.borrow_mut() = Some(Swarm::build(
                private,
                charter,
                log,
                args[1] == "drill",
                public.join("journal"),
            )?);
            swarm.borrow_mut().as_mut().unwrap().partition = args[1] == "partition";
            fs::copy(private.join("trust.json"), public.join("trust.json"))?;
            Ok(())
        },
        |s, r, t| swarm.borrow_mut().as_mut().unwrap().submit(s, r, t),
    )?;
    let mut swarm = swarm.into_inner().unwrap();
    if args[1] == "hold" {
        fs::write(private.join("running"), [])?;
        while !private.join("stop").is_file() {
            std::thread::sleep(Duration::from_secs(1));
            for node in &mut swarm.children {
                ensure!(
                    node.as_mut()
                        .context("missing child")?
                        .try_wait()?
                        .is_none(),
                    "validator exited"
                );
            }
        }
    }
    swarm.finish(&serde_json::from_slice(&fs::read(
        public.join("final.json"),
    )?)?)?;
    let pin: Waypoint = bcs::from_bytes(&fs::read(private.join("waypoint.bcs"))?)?;
    println!("pinned {pin} for offline verification");
    Ok(())
}
