// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! Synthetic, matched histories. No native observations or protocol shortcuts.
use std::io::{self, Write};
const ARMS: usize = 8;
struct Rng(u64);
impl Rng {
    fn sample(&mut self, n: u64) -> i64 {
        self.0 = self
            .0
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        ((self.0 >> 24) % n) as i64
    }
}
#[derive(Default, Clone, Copy, PartialEq, Debug)]
struct Account {
    surplus: i64,
    trades: u32,
    losses: u32,
    entrants: u32,
    capital: i64,
    successes: [i64; 3],
    attempts: [i64; 3],
    last: usize,
    fees: i64,
    refusals: u32,
}
fn main() -> io::Result<()> {
    let mut out = io::BufWriter::new(io::stdout().lock());
    let mut rng = Rng(190732);
    for id in 0..10080 {
        let regime = id % 24;
        let kind = regime % 8;
        let relative = [-45000, 0, 65000][regime / 8];
        let mut accounts = [Account {
            capital: 12_000_000,
            last: 3,
            ..Account::default()
        }; ARMS];
        for t in 0..200 {
            let mut value = 250000 + rng.sample(360000);
            match kind {
                1 if t >= 80 => value += 180000,
                2 if t >= 60 => value /= 5,
                3 if rng.sample(2) == 0 => value /= 3,
                7 if t >= 110 => value /= 2,
                _ => (),
            }
            let local = 310000 + rng.sample(110000);
            let costs = [
                135000 + rng.sample(115000),
                123000 + rng.sample(150000),
                140000 + rng.sample(100000) + relative,
            ];
            let asks = costs.map(|x| (x + 35000 + rng.sample(50000)).max(120000));
            let available = [true, kind != 5, kind != 5 || t < 80]
                .map(|a| a && rng.sample(100) >= if kind == 4 { 65 } else { 8 });
            let compatible = rng.sample(20) != 0;
            let verify = if kind == 6 { 98000 } else { 16000 };
            let demand_protection = kind == 7 || value > 520000;
            let mut selected = [None; ARMS];
            // Select using only current offers and this account's own past settlements.
            for (arm, acc) in accounts.iter().enumerate() {
                let mut best = value.min(local);
                for k in 0..3 {
                    if arm == 0
                        || (arm == 2 && k == 2)
                        || (arm == 1 && demand_protection)
                        || !available[k]
                        || (k == 2 && !compatible)
                        || asks[k] > acc.capital
                    {
                        continue;
                    }
                    let overhead = [0, 2000, 69000, 8000, 19000, 69000, 69000, 69000][arm];
                    let risk = if arm == 6 {
                        (acc.attempts[k] - acc.successes[k] + 1) * value / (acc.attempts[k] + 10)
                    } else {
                        0
                    };
                    let switching = if acc.last != 3 && k != acc.last {
                        4500
                    } else {
                        0
                    };
                    let total = asks[k] + verify + overhead + risk + switching;
                    if total < best {
                        selected[arm] = Some((k, overhead + switching + verify));
                        best = total;
                    }
                }
            }
            // No decision sees the current defaults, peer failure or outages.
            let draws = [0; 3].map(|_| rng.sample(100));
            let outage = rng.sample(1000);
            for (arm, a) in accounts.iter_mut().enumerate() {
                if let Some((k, overhead)) = selected[arm] {
                    a.trades += 1;
                    a.entrants += (k == 2) as u32;
                    a.last = k;
                    a.attempts[k] += 1;
                    a.surplus -= overhead;
                    let failed = draws[k]
                        < if k == 2 && (80..110).contains(&t) {
                            58
                        } else {
                            5
                        }
                        || (arm == 3 && outage < 20)
                        || (arm == 4 && outage < 7)
                        || ([2, 5, 6, 7].contains(&arm) && outage < 9);
                    if failed {
                        a.losses += 1;
                        a.surplus -= costs[k] / 4;
                        if arm == 1 {
                            a.capital -= asks[k]
                        }
                    } else {
                        a.surplus += value - costs[k];
                        a.successes[k] += 1;
                        a.capital -= asks[k];
                        a.fees += 10000;
                    }
                } else {
                    a.surplus += (value - local).max(0);
                    a.refusals += 1;
                }
                assert!(a.capital >= 0);
            }
            assert_eq!(accounts[5], accounts[7]);
        }
        write!(out, "{id} {regime}")?;
        for a in accounts {
            write!(
                out,
                " {} {} {} {} {} {} {}",
                a.surplus, a.trades, a.losses, a.entrants, a.capital, a.fees, a.refusals
            )?;
        }
        writeln!(out)?;
    }
    out.flush()
}
