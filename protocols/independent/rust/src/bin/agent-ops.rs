// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! Bounded chain-4 native client. Never accepts a remote signing request.
use ed25519_dalek::{Signer, SigningKey};
use serde_json::{json, Value};
use sha3::{Digest, Sha3_256};
use std::{
    fs,
    io::{self, Write},
    process::{Command, Stdio},
    thread::sleep,
    time::Duration,
};
type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
fn field(v: &mut Vec<u8>, b: &[u8]) {
    assert!(b.len() < 128);
    v.push(b.len() as u8);
    v.extend(b)
}
fn word(s: &str) -> Result<[u8; 32]> {
    let mut b = [0; 32];
    hex::decode_to_slice(s, &mut b)?;
    Ok(b)
}
fn n(x: &Value) -> Result<u64> {
    Ok(if let Some(n) = x.as_u64() {
        n
    } else {
        x.as_str().ok_or("missing number")?.parse()?
    })
}
fn rpc(port: u16, path: &str, raw: Option<&[u8]>) -> Result<Value> {
    let mut cmd = Command::new("/usr/bin/curl");
    cmd.args([
        "-q",
        "-sf",
        "--max-time",
        "5",
        "--noproxy",
        "*",
        "--max-filesize",
        "4194304",
    ]);
    if raw.is_some() {
        cmd.args([
            "-H",
            "Content-Type: application/x.libra2.signed_transaction+bcs",
            "--data-binary",
            "@-",
        ])
        .stdin(Stdio::piped());
    }
    let mut p = cmd
        .arg(format!("http://127.0.0.1:{port}/v1{path}"))
        .stdout(Stdio::piped())
        .spawn()?;
    if let Some(b) = raw {
        p.stdin.take().ok_or("stdin")?.write_all(b)?
    }
    let out = p.wait_with_output()?;
    if !out.status.success() {
        return Err("rpc".into());
    }
    Ok(serde_json::from_slice(&out.stdout)?)
}
fn main() -> Result<()> {
    let c: Value = serde_json::from_slice(&fs::read("mandate.json")?)?;
    let q: Value = serde_json::from_reader(io::stdin())?;
    let addr = c["address"].as_str().ok_or("address")?;
    let op = q["op"].as_str().ok_or("operation")?;
    let args = q["args"].as_array().ok_or("args")?;
    assert!(
        c["pin"] == q["pin"]
            && c["ops"].as_array().ok_or("ops")?.contains(&q["op"])
            && args.len() <= 8
    );
    let port = u16::try_from(n(&c["port"])?)?;
    let units = n(&c["units"])?;
    assert!(units <= 200000);
    let raw = if std::path::Path::new("pending.json").exists() {
        let old: Value = serde_json::from_slice(&fs::read("pending.json")?)?;
        assert_eq!(old["q"], q);
        hex::decode(old["raw"].as_str().ok_or("raw")?)?
    } else {
        let (seq, expiry) = if c["fixture"] == true {
            (1, 2000000000)
        } else {
            let head = rpc(port, "", None)?;
            assert_eq!(head["chain_id"], 4);
            let seq = n(&rpc(port, &format!("/accounts/{addr}"), None)?["sequence_number"])?;
            let bal = n(&rpc(
                port,
                &format!("/accounts/{addr}/balance/0x1::libra2_coin::Libra2Coin"),
                None,
            )?)?;
            assert!(bal >= 100 * units + n(&c["floor"])?);
            (seq, n(&head["ledger_timestamp"])? / 1000000 + 180)
        };
        let sk = SigningKey::from_bytes(&fs::read("secret")?.try_into().map_err(|_| "key")?);
        let pk = sk.verifying_key().to_bytes();
        let sender = word(addr.strip_prefix("0x").ok_or("sender")?)?;
        assert_eq!(
            sender.as_slice(),
            &Sha3_256::digest([pk.as_slice(), &[0]].concat())[..]
        );
        let target = c["target"]
            .as_str()
            .and_then(|s| s.strip_prefix("0x")?.strip_suffix("::lot"))
            .ok_or("target")?;
        let mut v = sender.to_vec();
        v.extend(seq.to_le_bytes());
        v.push(2);
        v.extend(word(target)?);
        field(&mut v, b"lot");
        field(&mut v, op.as_bytes());
        v.extend([0, args.len() as u8]);
        for a in args {
            if let Some(s) = a.as_str() {
                let mut b = vec![];
                field(&mut b, &word(s)?);
                field(&mut v, &b)
            } else {
                field(&mut v, &n(a)?.to_le_bytes())
            }
        }
        for num in [units, 100, expiry] {
            v.extend(num.to_le_bytes())
        }
        v.push(4);
        let mut msg = Sha3_256::digest(b"LIBRA::RawTransaction").to_vec();
        msg.extend(&v);
        v.push(0);
        field(&mut v, &pk);
        field(&mut v, &sk.sign(&msg).to_bytes());
        if c["fixture"] == true {
            println!("{}", hex::encode(v));
            return Ok(());
        }
        let mut tmp = fs::File::create("intent.tmp")?;
        serde_json::to_writer(&mut tmp, &json!({"q":q,"raw":hex::encode(&v)}))?;
        tmp.sync_all()?;
        fs::rename("intent.tmp", "pending.json")?;
        v
    };
    let id = format!(
        "0x{:x}",
        Sha3_256::new()
            .chain_update(Sha3_256::digest(b"LIBRA::Transaction"))
            .chain_update([0])
            .chain_update(&raw)
            .finalize()
    );
    if let Ok(x) = rpc(port, "/transactions", Some(&raw)) {
        if q["lost"] != true {
            assert_eq!(x["hash"], id)
        }
    }
    for _ in 0..300 {
        if let Ok(x) = rpc(port, &format!("/transactions/by_hash/{id}"), None) {
            if x["success"].is_boolean() {
                assert!(
                    x["hash"] == id
                        && format!(
                            "0x{:0>64}",
                            x["sender"]
                                .as_str()
                                .and_then(|s| s.strip_prefix("0x"))
                                .ok_or("sender")?
                        ) == addr
                        && n(&x["sequence_number"])?.to_le_bytes() == raw[32..40]
                        && n(&x["gas_used"])? <= units
                );
                println!("{id}");
                return Ok(());
            }
        }
        sleep(Duration::from_millis(160))
    }
    Err(format!("unresolved {id}").into())
}
