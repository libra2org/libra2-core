// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! Common random numbers. Units are thousands of experimental octas per period.
use std::io::{self, Write};
struct Draw(u64);
impl Draw {
    fn sample(&mut self) -> i64 {
        self.0 = self
            .0
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (self.0 >> 32) as i64 % 100
    }
}
fn history(data: &[[i64; 10]], regime: usize, policy: usize, fees: &[i64]) -> [i64; 16] {
    let mut capital = 4000i64;
    let mut stock = if regime == 1 { 42 } else { 115 };
    let (
        mut jobs,
        mut ticks,
        mut refused,
        mut failed,
        mut cost,
        mut frozen,
        mut customer,
        mut loss,
        mut repeated,
        mut bars,
        mut used,
        mut exits,
    ) = (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0);
    let mut suppliers = [0i64; 3];
    let mut operators = [0i64; 5];
    let mut total = 0;
    for (day, &[d, price, short, complex, review, down, challenge, cust, skill, late]) in
        data.iter().enumerate()
    {
        let demand = match regime {
            2 => 18,
            3 | 4 => 96,
            14 if day > 45 => 15,
            17 => 46,
            _ => 70,
        };
        let capacity = if regime == 18 { 1 } else { 3 };
        total -= 25;
        for v in &mut operators {
            *v -= 5
        }
        if day % 12 == 0 && day > 0 && *operators.iter().min().unwrap() < -150 {
            exits += 1;
            break;
        }
        if d >= demand {
            continue;
        }
        let batch = if regime == 3 {
            8
        } else if regime == 2 {
            1
        } else {
            2 + short % 3
        };
        let special = regime == 6 || complex < 25;
        let disruption = if regime == 15 { 28 } else { 5 };
        let ask = match regime {
            4 => 485,
            5 => 1350,
            16 => 420,
            _ => 780,
        } + price;
        let q = if policy == 6 {
            // Select on known volume and interruption risk, never the next outcome.
            if disruption > 20 {
                if batch > 1 {
                    5
                } else {
                    4
                }
            } else if batch >= 3 {
                3
            } else {
                2
            }
        } else {
            policy
        };
        // Policies 7-10 are controlled ablations of direct or native operation.
        let access = q != 0 && q != 7;
        let trained = q != 0 && q != 8;
        let pool = q != 0;
        if (!access && special)
            || (regime == 7 && short < 45)
            || (regime == 8 && review < 40)
            || (regime == 11 && down < 35)
        {
            refused += 1;
            continue;
        }
        let request = if pool && skill < 75 {
            (batch + 1) / 2
        } else {
            batch
        };
        if request > stock || batch > 8 {
            refused += 1;
            continue;
        }
        let mechanism = match q {
            7 | 8 => 1,
            9 => 5,
            10 => 3,
            _ => q,
        };
        let scale = if regime == 12 { 3 } else { 1 };
        let fee = if regime == 13 {
            fees[mechanism] / 2
        } else {
            fees[mechanism] * scale
        };
        let work = if trained { 65 } else { 100 };
        let materials = request * 125;
        let physical = materials + (work + 110) * batch;
        let service = physical + 90 * batch + if regime == 10 { 0 } else { 25 };
        let capital_cost = if regime == 17 { 18 } else { 8 };
        let floor = service + fee * batch + capital_cost;
        let ceiling = (ask - 40) * batch;
        if ceiling < floor || capital < 3200 + floor / 4 {
            failed += 1;
            continue;
        }
        let quote = floor + (ceiling - floor) / 3;
        stock -= request;
        bars += request;
        used += batch;
        let idx = (skill % capacity) as usize;
        if suppliers[idx] > 0 {
            repeated += 1
        }
        suppliers[idx] += batch;
        for v in &mut operators {
            *v += 18 * batch
        }
        let expense = service + fee * batch;
        capital -= expense / 4;
        ticks += work * batch;
        cost += fee * batch;
        let incident = challenge
            < if regime == 9 {
                40
            } else if regime == 10 {
                0
            } else {
                7
            };
        let crash = down < disruption;
        // Explicit hypothetical enforcement advantage. Equal control uses the same fault rules as replication.
        let interrupted = match mechanism {
            0 => false,
            1 | 2 => crash,
            3 => crash && late < 20,
            _ => crash && (late < 20 || q == 9),
        };
        let defaulted = regime == 19 && cust < 25;
        if interrupted || (defaulted && mechanism < 3) || (incident && review < 10) {
            loss += 1;
            frozen += expense / 4;
            total -= physical + fee * batch;
        } else {
            let incident_cost = if incident { 30 } else { 0 };
            capital += expense / 4 + quote - expense - incident_cost;
            jobs += batch;
            customer += ask * batch - quote;
            total += ask * batch - physical - fee * batch - incident_cost;
        }
    }
    [
        total,
        customer,
        capital - 4000,
        *operators.iter().min().unwrap(),
        jobs,
        bars,
        ticks,
        frozen,
        refused,
        failed,
        loss,
        exits,
        repeated,
        cost,
        used,
        1000 * suppliers.iter().map(|x| x * x).sum::<i64>() / (used * used).max(1),
    ]
}
fn main() {
    let a: Vec<i64> = std::env::args()
        .skip(1)
        .map(|s| s.parse().unwrap())
        .collect();
    let mut rng = Draw(a[0] as u64);
    let mut out = io::BufWriter::new(io::stdout().lock());
    for i in 0..a[1] {
        let data: Vec<[i64; 10]> = (0..100)
            .map(|_| std::array::from_fn(|_| rng.sample()))
            .collect();
        for p in 0..11 {
            let r = history(&data, (i % 20) as usize, p, &a[2..]);
            for x in r {
                write!(out, "{x} ").unwrap()
            }
            writeln!(out).unwrap();
        }
    }
}
