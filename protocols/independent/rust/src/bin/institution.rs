// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! ALink 0.7 channel signer. No access to native transaction keys is required.
use ed25519_dalek::{Signer, SigningKey};
use serde_json::{json, Value};
use std::{
    fs,
    io::{self, Read},
};
type Error = Box<dyn std::error::Error>;
fn plan(op: &str, x: &[u64]) -> Result<u64, Error> {
    Ok(match (op, x) {
        ("bid", [q, n, p, d, c]) => {
            if 21 * q <= *n && d <= c {
                q * p
            } else {
                0
            }
        },
        ("buy" | "reviewer", [_, _, _]) => x
            .iter()
            .enumerate()
            .filter(|(_, p)| **p > 0)
            .min_by_key(|(_, p)| *p)
            .map(|(i, _)| i as u64 + 1)
            .unwrap_or(0),
        ("quote", [c, b, free]) => {
            if c < b && c <= free {
                b - (b - c) / 5
            } else {
                0
            }
        },
        ("produce" | "inspect", [n, t, actual]) => {
            let mut parts = [t % 100, (t / 100) % 100, t / 10000];
            parts.sort();
            let best = if *t == 0 {
                20 * n
            } else {
                parts[0] * 10000 + parts[1] * 100 + parts[2]
            };
            if op == "produce" {
                best
            } else {
                u64::from(*actual == best)
            }
        },
        ("recover", [eligible, _, liability]) => u64::from(*eligible == 1 && *liability > 0),
        ("operate", [value, cost, free]) => {
            if value <= cost {
                4
            } else if cost > free {
                3
            } else if *value >= cost * 2 {
                2
            } else {
                1
            }
        },
        ("publish", [v]) => *v,
        _ => return Err("invalid operation".into()),
    })
}
fn main() -> Result<(), Error> {
    let mut raw = String::new();
    io::stdin().take(65537).read_to_string(&mut raw)?;
    let mut q: Value = serde_json::from_str(&raw)?;
    if raw.len() > 65536
        || q.to_string() != raw.trim_end_matches('\n')
        || q["profile"] != "0.7.0"
        || q.as_object().ok_or("message")?.len() != 7
    {
        return Err("profile".into());
    }
    for name in ["actor", "id", "method", "pin", "reference"] {
        let v = q[name].as_str().ok_or("field")?;
        if !(1..=96).contains(&v.len()) || !v.bytes().all(|b| (32..127).contains(&b)) {
            return Err("text".into());
        }
    }
    for key in ["pin", "reference"] {
        let value = q[key].as_str().ok_or("digest")?;
        if value.len() != 64
            || !value
                .bytes()
                .all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())
        {
            return Err("digest".into());
        }
    }
    let x = q["args"]
        .as_array()
        .ok_or("args")?
        .iter()
        .map(|v| v.as_u64().filter(|i| *i <= 100000000).ok_or("number"))
        .collect::<Result<Vec<_>, _>>()?;
    q["value"] = json!(plan(q["method"].as_str().ok_or("method")?, &x)?);
    let sk = SigningKey::from_bytes(fs::read("channel")?.as_slice().try_into()?);
    let signature = hex::encode(sk.sign(q.to_string().as_bytes()).to_bytes());
    println!("{}", json!({"body":q,"signature":signature}));
    Ok(())
}
