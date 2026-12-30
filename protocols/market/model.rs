// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! Paired non-native histories. Replay each seed, never previous policy outcomes.
struct Tape(u64);
impl Tape {
    fn draw(&mut self, n: i64) -> i64 {
        self.0 = self
            .0
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (self.0 >> 32) as i64 % n
    }
}
fn history(seed: u64, e: i64, policy: i64, gas: i64) -> [i64; 10] {
    let mut t = Tape(seed);
    let mut buyer = [4200_000i64; 3];
    let mut seller = [1_800_000i64; 3];
    let mut stock = [12; 3];
    let mut trend = [50; 3];
    let mut previous = [-1; 3];
    let mut markup = [40_000; 3];
    let mut accounting = [0; 10];
    let mut stopped = [false; 3];
    let mut last = 0;
    for period in 0..200 {
        let outage = e == 17 && t.draw(10) < 3;
        let cap = match e {
            6 | 21 => 1,
            7 => 5,
            12 => 1,
            _ => 2,
        };
        let mut slots = [cap; 3];
        let mut c = [0; 3];
        for k in 0..3 {
            c[k] = 165_000
                + t.draw(110_000)
                + if e == 10 && period >= 80 { 170000 } else { 0 }
                + if e == 12 { 80000 } else { 0 };
            if (e == 8 && period >= 60 && k == 0)
                || (e == 9 && period < 55 && k == 2)
                || (e == 20 && k != 0)
                || outage
                || stopped[k]
            {
                slots[k] = 0
            }
            if slots[k] > 0 {
                let carrying = stock[k] * if e == 11 { 10000 } else { 260 };
                seller[k] -= carrying;
                accounting[0] -= carrying;
                if seller[k] < 200000 {
                    slots[k] = 0;
                    stopped[k] = true;
                    accounting[7] += 1
                } else if stock[k] < 3 && seller[k] > 800000 {
                    stock[k] += 6;
                    seller[k] -= 360000;
                    accounting[0] -= 360000;
                }
            }
        }
        // Generate all opportunities in fixed tape order. The forecast cannot read draw.
        let mut requests = Vec::new();
        for b in 0..3 {
            let chance = match e {
                1 => 65,
                2 => {
                    if period > 95 {
                        95
                    } else {
                        22
                    }
                },
                3 => {
                    if period > 80 {
                        4
                    } else {
                        90
                    }
                },
                4 => {
                    if period % 40 < 20 {
                        85
                    } else {
                        20
                    }
                },
                5 => {
                    if (period / 25 + b) % 2 == 0 {
                        88
                    } else {
                        8
                    }
                },
                13 => 92,
                16 => 20 + t.draw(70),
                18 if b == 1 && period > 42 => 0,
                19 => 90,
                21 => 92,
                23 => 12,
                24 => 3,
                _ => 25 + t.draw(65),
            };
            let signal = if e == 16 || e == 5 && period % 25 < 5 {
                100 - chance
            } else {
                (chance + t.draw(31) - 15).clamp(1, 99)
            };
            let forecast = (trend[b as usize] * 2 + 3 * signal) / 5;
            let value = match e {
                13 => 340000,
                14 => 960000,
                22 => 372000,
                24 => 130000,
                _ => 380000 + t.draw(520000),
            };
            let bid = t.draw(100);
            let scarce = t.draw(100)
                < match e {
                    6 | 15 | 21 => 69,
                    7 => 2,
                    _ => 19,
                };
            let draw = t.draw(100) < chance;
            let mode = match policy {
                4 => 0,
                5 => 2,
                6 => {
                    if forecast > 40 {
                        2
                    } else {
                        0
                    }
                },
                7 => 1,
                9 => 3,
                _ => {
                    if forecast >= 80 {
                        1
                    } else if forecast > 45 {
                        2
                    } else {
                        0
                    }
                },
            };
            let priority = if mode == 0 {
                200
            } else if policy == 3 {
                100 - value / 10000
            } else {
                bid
            };
            requests.push((priority, b as usize, value, forecast, mode, scarce, draw));
        }
        requests.sort();
        for (_, b, v, f, mode, scarce, d) in requests {
            trend[b] = (3 * trend[b] + 100 * i64::from(d)) / 4;
            accounting[1] += i64::from(d);
            if mode == 3 || (mode == 0 && (!d || scarce)) {
                accounting[5] += i64::from(d);
                continue;
            }
            let mut offers = Vec::new();
            for k in 0..3 {
                if stock[k] < 1 || slots[k] < 1 {
                    continue;
                }
                let floor = c[k] + 60000 + gas + if e == 15 { 29000 } else { 0 };
                let price = match policy {
                    0 => 435000,
                    1 => floor + markup[k],
                    2 => floor + markup[k] / 2,
                    3 => floor + 18000,
                    _ => floor + 35000,
                };
                let premium = if mode == 2 { 26000 } else { 0 };
                let accept = match mode {
                    1 => v * f >= 100 * price,
                    2 => f * (v - price) > premium * 100,
                    _ => v >= price,
                };
                if price < floor || !accept || buyer[b] < price + premium + 350000 {
                    continue;
                }
                let rank = if policy <= 1 {
                    ((k as i64 + period + b as i64) % 3, price)
                } else {
                    (price, k as i64)
                };
                offers.push((rank, k, price, premium));
            }
            if offers.is_empty() {
                accounting[5] += i64::from(d);
                continue;
            }
            offers.sort();
            let (_, k, price, premium) = offers[0];
            slots[k] -= 1;
            let produce = d || mode == 1;
            let cost = if produce { c[k] } else { 0 } + if mode == 2 { 12000 } else { 0 } + gas;
            let pay = if produce { price } else { 0 } + premium;
            let benefit = if d { v } else { 0 };
            buyer[b] += benefit - pay;
            seller[k] += pay - cost;
            accounting[0] += benefit - cost;
            accounting[2] += i64::from(d);
            accounting[3] += premium;
            accounting[4] += if !d { pay } else { 0 };
            accounting[6] += i64::from(previous[b] != -1 && previous[b] != k as i64);
            accounting[8] += pay;
            accounting[9] += gas;
            if produce {
                stock[k] -= 1
            }
            previous[b] = k as i64;
            last = period;
        }
        for k in 0..3 {
            markup[k] = (markup[k] + if slots[k] == 0 { 4500 } else { -2500 }).clamp(8000, 130000)
        }
    }
    assert_eq!(
        buyer.iter().sum::<i64>() + seller.iter().sum::<i64>() - 18000000,
        accounting[0]
    );
    if last < 170 {
        accounting[7] += 10
    }
    accounting
}
fn main() {
    let gas = std::env::args().nth(1).unwrap().parse().unwrap();
    for i in 0..10560 {
        let seed = 180000000 + i;
        let env = (i % 24 + 1) as i64;
        for p in 0..=10 {
            let outcome = history(seed, env, if p == 10 { 8 } else { p }, gas);
            println!(
                "{} {} {} {}",
                i,
                env,
                p,
                outcome.map(|x| x.to_string()).join(" ")
            );
        }
    }
}
