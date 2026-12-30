// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! Shared exogenous opportunities. All values in thousands of test octas.
use std::io::{self, Write};
struct Draw(u64);
impl Draw {
    fn next(&mut self) -> i64 {
        self.0 = self
            .0
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        ((self.0 >> 32) % 100) as i64
    }
}
fn main() {
    let args: Vec<i64> = std::env::args()
        .skip(1)
        .map(|x| x.parse().unwrap())
        .collect();
    let mut rng = Draw(args[0] as u64);
    let mut out = io::BufWriter::new(io::stdout().lock());
    for h in 0..args[1] {
        let env = h % 16;
        let draws: Vec<[i64; 9]> = (0..100)
            .map(|_| std::array::from_fn(|_| rng.next()))
            .collect();
        for stress in [true, false] {
            for (a, unit) in [2, 5, args[2], 321, args[3]].iter().enumerate() {
                for isolated in [false, true] {
                    for policy in 0..5 {
                        let (
                            mut capital,
                            mut service,
                            mut supplier,
                            mut sales,
                            mut failed,
                            mut idle,
                        ) = (800, 0, 0, 0, 0, 0);
                        let mut remaining = 100;
                        for (day, [draw, risk, shock, info, common, price, cust, short, delay]) in
                            draws.iter().copied().enumerate()
                        {
                            let demand = match env {
                                1 => {
                                    if day % 10 < 5 {
                                        20
                                    } else {
                                        97
                                    }
                                },
                                12 => 96,
                                15 => 35,
                                _ => 72,
                            };
                            let quote = match env {
                                6 => 410,
                                11 => 1350,
                                12 => 395,
                                _ => 690,
                            } + price;
                            let cost = 155
                                + if env == 3 { day as i64 * 3 } else { 0 }
                                + if env == 13 { day as i64 } else { 0 };
                            let review = if env == 4 { 170 } else { 88 };
                            let risk = if env == 2 || env == 9 {
                                20 + risk / 3
                            } else {
                                3 + risk / 4
                            };
                            let inquiry =
                                policy == 4 && draw < demand && risk > 12 && capital > 100;
                            let admin = if isolated { 7 } else { 2 };
                            let down = stress && common < if env == 9 { 30 } else { 6 };
                            let outage = stress && (shock < risk || (env == 8 && short < 18));
                            let signal = if inquiry {
                                if (info < 86) == outage {
                                    75
                                } else {
                                    3
                                }
                            } else {
                                risk
                            };
                            let premium = 22 + price / 5;
                            let cover = match policy {
                                1 => true,
                                2 => draw < demand && premium < 39,
                                3 | 4 => draw < demand && signal * (quote - cost) > premium * 100,
                                _ => false,
                            } && capital > premium + 50;
                            let recurring = admin
                                + if cover { premium } else { 0 }
                                + if inquiry { 9 } else { 0 };
                            service += if cover { premium - 12 } else { 0 };
                            service -= 8;
                            supplier -= 10;
                            if capital < recurring {
                                idle += 1;
                                break;
                            }
                            capital -= recurring;
                            if draw >= demand
                                || remaining == 0
                                || (env == 7 && short < 55)
                                || (env == 15 && short < 65)
                            {
                                idle += 1;
                                continue;
                            }
                            let friction = if env == 5 { *unit / 3 } else { 0 };
                            let debit = cost + review + unit + friction;
                            if debit + 36 > capital || debit >= quote {
                                idle += 1;
                                continue;
                            }
                            capital -= debit;
                            remaining -= 1;
                            service += review - 59;
                            supplier += cost - 131;
                            let infrastructure = down && (!isolated || a <= 1 || delay < 8);
                            let missing = stress
                                && ((env == 14 && cust < 40)
                                    || (env == 10 && delay < 30)
                                    || (env == 4 && short < 15));
                            if infrastructure || missing || (outage && !cover) {
                                failed += 1;
                                continue;
                            }
                            capital += quote - if outage { 35 } else { 0 };
                            sales += 1;
                        }
                        writeln!(
                            out,
                            "{} {} {} {} {}",
                            capital - 800,
                            sales,
                            failed,
                            idle,
                            supplier.min(service)
                        )
                        .unwrap();
                    }
                }
            }
        }
    }
}
