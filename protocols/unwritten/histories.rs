// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! Synthetic paired histories. One unit equals one thousand test octas.
use std::io::{self, Write};
#[derive(Default, Clone, Copy)]
struct Outcome {
    buyer: i64,
    seller: i64,
    verifier: i64,
    firm: i64,
    losses: i64,
    locks: i64,
    failed: i64,
    used: i64,
    refused: i64,
    duration: i64,
    survived: i64,
    waste: i64,
    capital: i64,
    service: i64,
    shocks: i64,
    after: i64,
    consumed: i64,
    stock: i64,
}
impl Outcome {
    fn surplus(self) -> i64 {
        self.buyer + self.seller + self.verifier + self.firm
    }
    fn values(self) -> [i64; 19] {
        [
            self.surplus(),
            self.buyer,
            self.seller,
            self.verifier,
            self.firm,
            self.losses,
            self.locks,
            self.failed,
            self.used,
            self.refused,
            self.duration,
            self.survived,
            self.waste,
            self.capital,
            self.service,
            self.shocks,
            self.after,
            self.consumed,
            self.stock,
        ]
    }
}
fn run(
    stream: &[[u32; 12]],
    env: usize,
    method: usize,
    policy: usize,
    investment: usize,
    quiet: bool,
    gas: i64,
    missing: usize,
) -> Outcome {
    let mut r = Outcome::default();
    let (mut cash, mut stock, mut supplier, mut evidence, mut review_pool) =
        (3500, 220, 1200, 0, 420);
    let (mut active, mut risk, mut delay, mut interrupted) = (true, 8, 0, false);
    for (time, x) in stream.iter().enumerate() {
        let demand = if env == 6 && time > 30 { 75 } else { 770 };
        let eligible = x[0] < demand;
        let novel = env == 7 && time >= 32;
        let margin = if env == 9 {
            25
        } else if novel {
            330
        } else {
            165
        };
        let interruption = !quiet
            && ((env == 1 && time == 26)
                || (env == 5 && time % 20 == 12)
                || (env == 8 && x[1] < 70));
        let downtime = (env == 2 && x[2] < 140) || (env == 8 && x[1] < 70);
        let supply_loss = x[3] < if env == 3 { 165 } else { 19 };
        let shortage = x[4] < if env == 4 { 230 } else { 23 };
        let distress = supplier < 1000;
        let external = interruption || downtime || supply_loss || shortage;
        let standby = investment == 1 || (investment == 2 && risk >= 14 && cash >= 850);
        risk = (risk * 9 + if external { 100 } else { 0 }) / 10;
        if !active {
            r.refused += i64::from(eligible);
            continue;
        }
        // No returns on existence. Only realized receipts fund future operations.
        let overhead = [0, 2, 4][policy] + if standby { 9 } else { 0 } + i64::from(evidence > 0);
        cash -= overhead;
        r.firm -= overhead;
        r.service += overhead;
        if interruption {
            interrupted = true;
            r.shocks += 1;
            if policy == 0 || missing == 1 || missing == 2 || missing == 5 {
                active = false;
                r.refused += i64::from(eligible);
                continue;
            }
            let rebuild = if policy == 1 { 80 } else { 45 } + if missing == 3 { 115 } else { 0 };
            delay =
                (if policy == 1 { 3 } else { 2 }) - i64::from(standby) + i64::from(missing == 4);
            cash -= rebuild;
            r.firm -= rebuild;
            if missing == 6 {
                risk = 8
            }
        }
        if delay > 0 {
            delay -= 1;
            r.duration += 1;
            r.refused += i64::from(eligible);
            continue;
        }
        if cash < 300 || supplier <= 0 || review_pool <= 0 {
            r.failed = 1;
            active = false;
            continue;
        }
        if !eligible {
            if env == 6 && time > 34 {
                r.waste += overhead
            }
            continue;
        }
        let qty = if novel { 4 } else { 2 };
        let cost = 210 + if distress { 45 } else { 0 } + if novel { 75 } else { 0 };
        let price = 260 + margin + if novel { 75 } else { 0 };
        let charge = [2, 8, 15, gas][method];
        if stock < qty
            || cash - 300 < cost + 50 + charge
            || evidence >= 96
            || (shortage && !standby)
            || (distress && x[5] < 200)
            || price <= cost + 50 + charge
        {
            r.refused += 1;
            continue;
        }
        if x[6] < 27 {
            r.refused += 1;
            r.firm -= 3;
            cash -= 3;
            continue;
        }
        cash -= cost + 50 + charge;
        r.firm -= cost + 50 + charge;
        stock -= qty;
        evidence += 1;
        let replacement = standby && supply_loss && x[7] < 870;
        let valid = !supply_loss || replacement;
        let absent = x[8] < 31;
        let default = method == 0 && (absent || x[9] < 25);
        let blocked = downtime && (method < 2 || env == 8);
        let lock = if blocked { 4 } else { 1 };
        r.locks += lock * (price + cost);
        let review = if shortage { 63 } else { 36 };
        review_pool += 50 - review;
        r.verifier += 50 - review;
        let expense = if replacement {
            250
        } else if valid {
            176
        } else {
            108
        };
        let supplier_paid = valid && !default;
        let seller = if supplier_paid {
            cost - expense
        } else {
            -expense
        };
        supplier += seller;
        r.seller += seller;
        if !supplier_paid {
            r.losses += expense;
            cash += cost;
            r.firm += cost
        }
        if valid {
            if !default {
                cash += price;
                r.firm += price;
                r.buyer -= price
            }
            if !absent && x[10] >= 17 && (!blocked || x[11] >= 300) {
                r.buyer += price + 125;
                r.used += 1;
                r.consumed += price + 125;
                if interrupted {
                    r.after += price - cost - 50 - charge
                }
            }
        }
        cash -= lock;
        r.firm -= lock;
    }
    r.capital = cash;
    r.stock = stock;
    r.survived = i64::from(active);
    assert_eq!(r.firm, cash - 3500);
    r
}
fn main() {
    let args: Vec<_> = std::env::args().collect();
    let mut seed: u64 = args[1].parse().unwrap();
    let count: usize = args[2].parse().unwrap();
    let gas: i64 = args[3].parse().unwrap();
    let mut out = io::BufWriter::new(io::stdout().lock());
    for i in 0..count {
        let mut xs = [[0; 12]; 100];
        for row in &mut xs {
            for v in row {
                seed = seed
                    .wrapping_mul(6364136223846793005)
                    .wrapping_add(1442695040888963407);
                *v = ((seed >> 32) % 1000) as u32
            }
        }
        for m in 0..4 {
            for b in 0..3 {
                for c in 0..3 {
                    let arm = |quiet, g, k| run(&xs, i % 10, m, b, c, quiet, g, k);
                    let normal = arm(false, gas, 0);
                    let shadow = arm(true, gas, 0);
                    for v in normal.values().into_iter().chain([shadow.surplus()]) {
                        write!(out, "{} ", v).unwrap()
                    }
                    if m == 3 {
                        assert_eq!(
                            arm(false, 15, 0).values(),
                            run(&xs, i % 10, 2, b, c, false, gas, 0).values()
                        );
                        if b == 2 && c == 2 {
                            for k in 1..=6 {
                                write!(out, "{} ", normal.surplus() - arm(false, gas, k).surplus())
                                    .unwrap()
                            }
                            for cost in [0, gas / 2, gas * 2] {
                                write!(out, "{} ", arm(false, cost, 0).surplus()).unwrap()
                            }
                        }
                    }
                }
            }
        }
        writeln!(out).unwrap()
    }
}
