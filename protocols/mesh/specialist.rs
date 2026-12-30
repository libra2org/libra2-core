// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! AgentMesh quote calculator, intentionally without key or network access.
fn main() {
    let input: Result<Vec<u32>, _> = std::env::args().skip(1).map(|s| s.parse()).collect();
    let [available, units, cost, readiness, risk, ceiling, expiry, now]: [u32; 8] =
        input.expect("integer").try_into().expect("eight inputs");
    assert!((1..=16).contains(&units) && cost > 0);
    let minimum =
        u64::from(units.div_ceil(2)) * u64::from(cost) + u64::from(readiness) + u64::from(risk);
    let offer = now < expiry && available >= units && minimum <= u64::from(ceiling);
    println!(
        r#"{{"version":"0.9.0","capability":"strip.cut","quantity":{units},"minimum":{minimum},"expires":{expiry},"offer":{offer},"requires":"compatible pairs and certified reservation"}}"#
    );
}
