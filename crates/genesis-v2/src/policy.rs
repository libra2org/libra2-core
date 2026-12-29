// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Integer policy VM. Only these two programs are selected by governance.
use anyhow::{anyhow, bail, ensure, Result};
use sha2::{Digest, Sha256};

pub fn execute(code: &[u8], features: [u64; 5], fuel: &mut u64) -> Result<u64> {
    ensure!(code.len() <= 160, "frame");
    let mut stack = Vec::with_capacity(8);
    let mut stream = code.iter().copied();
    let mut count = 0;
    while let Some(op) = stream.next() {
        count += 1;
        ensure!(count <= 32 && *fuel > 0, "fuel");
        *fuel -= 1;
        let pop = |s: &mut Vec<u64>| s.pop().ok_or_else(|| anyhow!("stack underflow"));
        let val = match op {
            1..=5 => features[(op - 1) as usize],
            16 => u32::from_be_bytes(
                stream
                    .by_ref()
                    .take(4)
                    .collect::<Vec<_>>()
                    .try_into()
                    .map_err(|_| anyhow!("literal"))?,
            ) as u64,
            20 => pop(&mut stack)?.isqrt(),
            17 | 18 | 19 | 21 => {
                let y = pop(&mut stack)?;
                let x = pop(&mut stack)?;
                match op {
                    17 => x.checked_add(y),
                    18 => x.checked_mul(y),
                    19 => x.checked_div(y),
                    _ => Some((x <= y) as u64),
                }
                .ok_or_else(|| anyhow!("arithmetic"))?
            },
            _ => bail!("opcode"),
        };
        ensure!(stack.len() < 8, "stack overflow");
        stack.push(val);
    }
    ensure!(stack.len() == 1, "result");
    Ok(stack[0])
}

fn model(weight: u32) -> Vec<u8> {
    let mut code = vec![
        1, 16, 0, 0, 0, 1, 17, 16, 0, 0, 39, 16, 18, 2, 16, 0, 0, 0, 2, 17, 19, 3, 16,
    ];
    code.extend((weight * weight).to_be_bytes());
    code.extend([18, 2, 16, 0, 0, 0, 1, 17, 19, 20, 17]);
    code
}

pub fn choose(
    turn: u64,
    buyer: usize,
    cash: u64,
    focus: bool,
    stats: &[[[u64; 2]; 2]],
) -> Result<(usize, Vec<u64>, u64)> {
    ensure!(
        (3..=12).contains(&stats.len()) && turn < 2000 && buyer < stats.len(),
        "frame"
    );
    let data = Sha256::digest(format!("lab1/17/{turn}/{buyer}").as_bytes());
    let input: Vec<_> = data[..8 * (1 + usize::from(data[0] / 64))]
        .iter()
        .map(|x| u64::from(x % 64))
        .collect();
    let mut fuel = 512;
    ensure!(
        execute(&[5, 4, 21], [0, 0, 0, cash, 9], &mut fuel)? == 1,
        "budget"
    );
    let code = model(if focus { 1250 } else { 3700 });
    let mut board = vec![];
    for (i, history) in stats.iter().enumerate() {
        if i == buyer {
            continue;
        }
        let [ok, n] = history[(input.len() > 16) as usize];
        let score = execute(
            &code,
            [ok, n, (turn + 2).ilog2() as u64 + 1, cash, 9],
            &mut fuel,
        )?;
        board.push((score, (turn as usize + stats.len() - i) % stats.len(), i));
    }
    Ok((board.into_iter().max().unwrap().2, input, 512 - fuel))
}

// First two MT19937 words after CPython's one-word init_by_array.
// Wrapping here is part of MT, never used for accounting.
pub fn available(turn: u32, seller: u32, large: bool) -> bool {
    let seed = (17 * 100003 + turn) * 53 + seller + 987654;
    let mut mt = [0_u32; 624];
    mt[0] = 19650218;
    for i in 1..624 {
        let x = mt[i - 1];
        mt[i] = 1812433253_u32
            .wrapping_mul(x ^ (x >> 30))
            .wrapping_add(i as u32);
    }
    let mut i = 1;
    for pass in 0..2 {
        for _ in 0..624 - pass {
            let x = mt[i - 1];
            let a =
                mt[i] ^ (x ^ (x >> 30)).wrapping_mul(if pass == 0 { 1664525 } else { 1566083941 });
            mt[i] = if pass == 0 {
                a.wrapping_add(seed)
            } else {
                a.wrapping_sub(i as u32)
            };
            i += 1;
            if i == 624 {
                mt[0] = mt[623];
                i = 1;
            }
        }
    }
    mt[0] = 1 << 31;
    let word = |i: usize| {
        let y = (mt[i] & 0x80000000) | (mt[i + 1] & 0x7FFFFFFF);
        let mut x = mt[i + 397] ^ (y >> 1) ^ if y & 1 != 0 { 0x9908B0DF } else { 0 };
        x ^= x >> 11;
        x ^= (x << 7) & 0x9D2C5680;
        x ^= (x << 15) & 0xEFC60000;
        x ^ (x >> 18)
    };
    let sample = ((word(0) >> 5) as u64) << 26 | (word(1) >> 6) as u64;
    sample
        < if large == (seller % 2 == 1) {
            8646911284551352
        } else {
            4323455642275676
        }
}

#[test]
fn invalid_bytecode() {
    for code in [
        vec![1, 1, 17],
        vec![1, 1, 18],
        vec![2, 2, 19],
        vec![0],
        vec![1; 9],
        vec![16],
        vec![20],
        vec![1, 2],
        vec![1; 161],
    ] {
        assert!(execute(&code, [u64::MAX, 0, 0, 0, 0], &mut 512).is_err());
    }
    assert!(execute(&[1], [0; 5], &mut 0).is_err());
    let mut program = vec![1];
    program.extend([20; 32]);
    assert!(execute(&program, [0; 5], &mut 512).is_err());
}
