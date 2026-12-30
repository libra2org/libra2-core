// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! Verify only the public economics of a workshop offer. No wallet access.
use serde_json::json;
use sha2::{Digest, Sha256};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let a = std::env::args().skip(1).collect::<Vec<_>>();
    if a.len() != 9
        || a[0] != "offer"
        || a[3] == a[4]
        || !a[1..5].iter().all(|x| {
            x.len() == 64
                && x.bytes()
                    .all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())
        })
    {
        return Err("invalid counterparties".into());
    }
    let qty = a[5..]
        .iter()
        .map(|s| s.parse::<u64>())
        .collect::<Result<Vec<_>, _>>()?;
    if !qty.iter().zip(&a[5..]).all(|(n, s)| &n.to_string() == s)
        || !(1..=2).contains(&qty[0])
        || !qty[1..3].iter().all(|n| (10..=89).contains(n))
        || !(120000..=650000).contains(&qty[3])
    {
        return Err("outside profile".into());
    }
    let terms = hex::encode(Sha256::digest(serde_json::to_vec(&a)?));
    println!(
        "{}",
        json!({"terms":terms,"net":qty[3]-10000,"code":if qty[1]+qty[2]<=98 {1} else {2}})
    );
    Ok(())
}
