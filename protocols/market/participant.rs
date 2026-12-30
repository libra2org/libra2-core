// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! Independent ALink decision command. A refusal is 0. Malformed requests fail.
fn main() {
    let mut args = std::env::args().skip(1);
    assert_eq!(args.next().unwrap(), "1.0.0-rc.1");
    let role = args.next().unwrap();
    let a: Vec<i64> = args
        .map(|s| {
            let v = s.parse::<u32>().unwrap();
            assert!(v <= 100_000_000 && s == v.to_string());
            i64::from(v)
        })
        .collect();
    let [kind, x, y, z, book @ ..] = &a[..] else {
        panic!("terms")
    };
    assert!(*kind <= 2);
    let fee_ok = |f: i64| f <= 50_000 && (*kind == 2 || f == 0);
    if role == "sell" {
        assert!(book.is_empty() && fee_ok(*z));
        let price = x + y;
        println!(
            "{}",
            if (220_000..=650_000).contains(&price) {
                price
            } else {
                0
            }
        );
        return;
    }
    assert!(role == "buy" && *y <= 100 && book.len() % 3 == 0 && book.len() <= 12);
    let mut seen = std::collections::BTreeSet::new();
    let mut winner = (i64::MAX, 0);
    for t in book.chunks_exact(3) {
        let (n, p, f) = (t[0], t[1], t[2]);
        assert!(
            (4..=7).contains(&n) && seen.insert(n) && (220_000..=650_000).contains(&p) && fee_ok(f)
        );
        if p + f <= *x && (*kind != 0 || *y >= 20) && (*kind != 2 || y * (z - p) > 100 * f) {
            winner = winner.min((p + f, n));
        }
    }
    println!("{}", winner.1);
}
