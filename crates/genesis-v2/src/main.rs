// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

#![forbid(unsafe_code)]
use anyhow::{anyhow, bail, Result};
use genesis_v2::*;
use std::path::Path;
fn main() -> Result<()> {
    let args = std::env::args().collect::<Vec<_>>();
    match args.get(1).map(String::as_str) {
        Some("service") if args.len() == 4 => lab::service(
            Path::new(&args[2]),
            hex::decode(&args[3])?
                .try_into()
                .map_err(|_| anyhow!("key"))?,
        ),
        Some("replay") if args.len() == 4 => {
            lab::run(Path::new(&args[2]), args[3].parse()?, |before, r, after| {
                let relay = [1; 32];
                Profile::new(relay, before)?.validate(relay, &Profile::new(relay, after)?.args(r)?)
            })
        },
        _ => bail!("usage: genesis-v2 replay FRESH_DIRECTORY ORDERS"),
    }
}
