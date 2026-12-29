// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! ALink 0.4. Local economic grants, no transaction signer access.
use ed25519_dalek::{Signature, Signer, SigningKey, VerifyingKey};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    fs,
    io::{self, Read, Write},
    os::unix::fs::OpenOptionsExt,
};

fn exclusive(path: &str, data: &[u8]) -> io::Result<()> {
    let mut f = fs::OpenOptions::new()
        .create_new(true)
        .write(true)
        .mode(0o600)
        .open(path)?;
    f.write_all(data)?;
    f.sync_all()
}
fn verify(key: &Value, sig: &Value, data: &Value) -> Result<(), Box<dyn std::error::Error>> {
    let k = VerifyingKey::from_bytes(
        &hex::decode(key.as_str().ok_or("key")?)?
            .try_into()
            .map_err(|_| "key")?,
    )?;
    let encoded = sig.as_str().ok_or("sig")?;
    if hex::encode(hex::decode(encoded)?) != encoded {
        return Err("signature encoding".into());
    }
    k.verify_strict(
        &serde_json::to_vec(data)?,
        &Signature::from_slice(&hex::decode(sig.as_str().ok_or("sig")?)?)?,
    )?;
    Ok(())
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut data = vec![];
    io::stdin().take(8193).read_to_end(&mut data)?;
    if data.len() > 8192 {
        return Err("length".into());
    }
    let x: Value = serde_json::from_slice(&data)?;
    let mode = x[0].as_str().ok_or("mode")?;
    if mode == "init" {
        let mut key = [0u8; 32];
        getrandom::fill(&mut key).map_err(|_| "entropy")?;
        exclusive("key", &key)?;
    }
    let sk = SigningKey::from_bytes(&fs::read("key")?.try_into().map_err(|_| "key")?);
    let me = hex::encode(sk.verifying_key().as_bytes());
    if mode == "init" {
        println!("{}", json!(me));
        return Ok(());
    }
    let q = &x[1];
    let spec: Value = serde_json::from_str(include_str!("../../../../institution/spec.json"))?;
    let i = q[6].as_u64().filter(|i| *i < 8).ok_or("cursor")? as usize;
    let mut grant: Vec<Value> = serde_json::from_slice(&fs::read("grant")?)?;
    if grant.len() != 10 {
        return Err("grant".into());
    }
    grant.insert(6, json!(i));
    grant.insert(7, spec["methods"][i].clone());
    let now = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)?
        .as_secs();
    if q != &json!(grant)
        || q[0] != "0.4.0"
        || q[8].as_u64().ok_or("ttl")? <= now
        || q[4] == q[5]
        || q[if mode == "serve" { 5 } else { 4 }] != me
    {
        return Err("pin".into());
    }
    if i > 0 {
        let prefix = if mode == "serve" { "serve" } else { "accept" };
        if fs::read(format!("{}{}", prefix, i - 1))?.len() != 32 {
            return Err("cursor gap".into());
        }
    }
    if mode == "issue" {
        println!(
            "{}",
            json!(hex::encode(sk.sign(&serde_json::to_vec(q)?).to_bytes()))
        );
        return Ok(());
    }
    verify(&q[4], &x[2], q)?;
    let h = x[4].as_u64().ok_or("version")?;
    let tx = x[3].as_str().ok_or("hash")?;
    if tx.len() != 64
        || hex::encode(hex::decode(tx)?) != tx
        || h >= 1 << 53
        || (h > 0) != (i >= 6)
        || (tx != "0".repeat(64)) != (i >= 6)
    {
        return Err("receipt".into());
    }
    let ans = json!([q, x[2], spec["statuses"][i], tx, h]);
    let data = serde_json::to_vec(&ans)?;
    let result = match mode {
        "serve" => json!(hex::encode(sk.sign(&data).to_bytes())),
        "accept" => {
            verify(&q[5], &x[5], &ans)?;
            spec["statuses"][i].clone()
        },
        _ => return Err("mode".into()),
    };
    let slot = format!("{mode}{i}");
    let record = Sha256::digest(&data);
    if let Err(e) = exclusive(&slot, &record) {
        if e.kind() != io::ErrorKind::AlreadyExists || fs::read(&slot)? != record.to_vec() {
            return Err(e.into());
        }
    }
    println!("{result}");
    Ok(())
}
