// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Separate, local utility experiment. No main-network capabilities or funds.
use anyhow::{bail, ensure, Result};
use ed25519_dalek::{Keypair, Signer};
use genesis_v2::{digest, lab::keypair, verify, Key};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{
    io::{BufRead, BufReader, Read, Write},
    process::{Command, Stdio},
    time::Instant,
};
const SERVICE: &str = "build.manifest.sha256.v1";
const MAX: usize = 1024 * 1024;

#[derive(Serialize, Deserialize)]
struct Permit {
    network: Key,
    buyer: Key,
    worker: Key,
    slot: u8,
    expected: Key,
    input: Key,
    price: u64,
}
#[derive(Serialize, Deserialize)]
struct Task {
    permit: Permit,
    sig: Vec<u8>,
    data: Vec<u8>,
}
fn sha(bytes: &[u8]) -> Key {
    Sha256::digest(bytes).into()
}
fn serve(worker: Keypair, buyer: Key, network: Key, expected: Key) -> Result<()> {
    println!("{}", hex::encode(worker.public.to_bytes()));
    let mut stdin = std::io::stdin().lock();
    for slot in 0..2 {
        let mut len = [0; 4];
        stdin.read_exact(&mut len)?;
        let len = u32::from_le_bytes(len) as usize;
        ensure!(len <= MAX + 512, "message");
        let mut buf = vec![0; len];
        stdin.read_exact(&mut buf)?;
        let task: Task = bcs::from_bytes(&buf)?;
        let p = task.permit;
        ensure!(
            p.network == network
                && p.buyer == buyer
                && p.worker == worker.public.to_bytes()
                && p.price == 9
                && p.slot == slot
                && task.data.len() <= MAX
                && p.expected == expected,
            "scope"
        );
        let op = digest(&(SERVICE, &p));
        verify(&buyer, &op, &task.sig)?;
        let actual = sha(&task.data);
        ensure!(actual == p.input, "substitution");
        let verdict = actual == expected;
        let receipt = worker.sign(&digest(&(op, verdict))).to_bytes();
        println!("{} {}", verdict, hex::encode(receipt));
    }
    Ok(())
}
fn key(s: &str) -> Result<Key> {
    hex::decode(s)?
        .try_into()
        .map_err(|_| anyhow::anyhow!("key"))
}
fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().collect();
    if args.len() == 5 && args[1] == "check" {
        return serve(keypair(), key(&args[2])?, key(&args[3])?, key(&args[4])?);
    }
    if args.len() != 2 {
        bail!("manifest-lab PINNED_SHA256 < artifact");
    }
    let expected = key(&args[1])?;
    let mut bytes = vec![];
    std::io::stdin()
        .take(MAX as u64 + 1)
        .read_to_end(&mut bytes)?;
    ensure!(!bytes.is_empty() && bytes.len() <= MAX, "artifact size");
    let buyer = keypair();
    let id = buyer.public.to_bytes();
    let network = keypair().public.to_bytes();
    let mut child = Command::new(std::env::current_exe()?)
        .env_clear()
        .args([
            "check",
            &hex::encode(id),
            &hex::encode(network),
            &hex::encode(expected),
        ])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()?;
    let mut output = BufReader::new(child.stdout.take().unwrap());
    let mut line = String::new();
    output.read_line(&mut line)?;
    let worker = key(line.trim())?;
    let mut cash = [18, 0];
    let mut decisions = vec![];
    for slot in 0..2 {
        if slot == 1 {
            bytes[0] ^= 1;
        }
        ensure!(
            cash[0] >= 9 && !decisions.contains(&sha(&bytes)),
            "consumer budget or duplicate"
        );
        let now = Instant::now();
        let direct = sha(&bytes) == expected;
        let baseline = now.elapsed().as_nanos();
        let started = Instant::now();
        let permit = Permit {
            network,
            buyer: id,
            worker,
            slot,
            expected,
            input: sha(&bytes),
            price: 9,
        };
        let op = digest(&(SERVICE, &permit));
        let sig = buyer.sign(&op).to_bytes().to_vec();
        let task = Task {
            permit,
            sig,
            data: bytes.clone(),
        };
        let msg = bcs::to_bytes(&task)?;
        let pipe = child.stdin.as_mut().unwrap();
        pipe.write_all(&(msg.len() as u32).to_le_bytes())?;
        pipe.write_all(&msg)?;
        pipe.flush()?;
        line.clear();
        output.read_line(&mut line)?;
        let (decision, proof) = line
            .trim()
            .split_once(' ')
            .ok_or_else(|| anyhow::anyhow!("response"))?;
        let decision = decision.parse::<bool>()?;
        verify(&worker, &digest(&(op, decision)), &hex::decode(proof)?)?;
        ensure!(decision == direct, "incorrect classification");
        cash[0] -= 9;
        cash[1] += 9;
        decisions.push(task.permit.input);
        println!(
            "{}",
            serde_json::json!({"service":SERVICE,"slot":slot,"artifact":hex::encode(task.permit.input),
            "decision":if decision{"accept into local queue"}else{"quarantine"},"no_trade":"unclassified","direct_ns":baseline,
            "verified_ns":started.elapsed().as_nanos(),"bytes":bytes.len(),"cash":cash})
        );
    }
    ensure!(child.wait()?.success(), "service failed");
    Ok(())
}
