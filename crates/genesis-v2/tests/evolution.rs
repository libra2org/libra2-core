// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

use ed25519_dalek::{Keypair, Signer};
use genesis_v2::lab::{evolution::*, keypair, Agents};

struct Harness {
    state: Book,
    keys: Vec<Keypair>,
}
impl Harness {
    fn new() -> Self {
        let (_, mut charter) = Agents::bootstrap(
            [0; 32],
            std::array::from_fn(|_| keypair().public.to_bytes()),
            32,
        );
        let keys: Vec<_> = (0..15).map(|_| keypair()).collect();
        for (j, key) in keys[..6].iter().enumerate() {
            charter.founders[j % 3].roles[j / 3] = key.public.to_bytes();
        }
        charter.policy = policy();
        charter.gate = keys[6].public.to_bytes();
        charter.issuer = keys[7].public.to_bytes();
        let extra: Vec<_> = keys[8..14]
            .iter()
            .map(|k| hex::encode(k.public.to_bytes()))
            .collect();
        charter.nonce = hash("admission", &extra).unwrap();
        let mut rig = Self {
            state: Book::genesis(&charter).unwrap(),
            keys,
        };
        rig.commit(
            "enroll",
            &[],
            &[0, 1, 2, 7, 8, 10, 12],
            &serde_json::to_string(&extra).unwrap(),
        );
        for _ in 0..4 {
            rig.commit("fund", &[], &[0, 1, 2], "");
        }
        assert_eq!(rig.state.cash, [110, 110, 30, 20, 10, 10, 10, 0]);
        rig
    }
    fn request(&self, op: &str, ts: &[Terms], ids: &[usize], data: &str) -> Packet {
        let b = &self.state;
        let cmd = Command(
            "af".repeat(32),
            101,
            b.generation,
            b.rev,
            op.into(),
            ts.into(),
            data.into(),
            b.charter.clone(),
        );
        let h = hash("intent", &cmd).unwrap();
        Packet(
            cmd,
            ids.iter()
                .map(|k| hex::encode(self.keys[*k].sign(&h).to_bytes()))
                .collect(),
            0,
        )
    }
    fn commit(&mut self, op: &str, ts: &[Terms], ids: &[usize], data: &str) {
        let req = self.request(op, ts, ids, data);
        let next = self.state.next(&req, 100).unwrap();
        let args = next.args(&req).unwrap();
        let payer = genesis_v2::lab::production::unhex(&next.gas[0]).unwrap();
        let prior = self.state.profile().unwrap();
        validate(&prior, payer, &args, 100).unwrap();
        let mut bad = args.clone();
        bad[5][0] ^= 1;
        assert!(validate(&prior, payer, &bad, 100).is_err());
        assert!(next.next(&req, 100).is_err());
        self.state = next;
    }
    fn deny(&self, op: &str, ts: &[Terms], ids: &[usize]) {
        assert!(
            self.state
                .next(&self.request(op, ts, ids, ""), 100)
                .is_err(),
            "{op}"
        );
    }
}
const BOARD: &[usize] = &[2, 7, 8];
const BOTH: &[usize] = &[0, 1, 2, 3, 9];
const START: &[usize] = &[0, 1, 2, 3, 7, 8, 9];
const X: &[usize] = &[0, 2, 3, 9];
const Y: &[usize] = &[1, 2, 3, 9];
const PAIR: [Terms; 2] = [
    [0, 0, 7, 10, 1, 8, 0, 5, 1, 1],
    [1, 1, 5, 10, 1, 8, 0, 5, 1, 1],
];
fn artifact() -> String {
    "ab".repeat(32)
}
fn active() -> Harness {
    let mut h = Harness::new();
    h.commit("form", &[], BOARD, "");
    h
}
#[test]
fn independent_claims_and_fresh_authority() {
    let mut h = active();
    let old = h.request("bind", &PAIR, START, &artifact());
    h.commit("bind", &PAIR, START, &artifact());
    h.commit("pay", &PAIR[..1], X, "");
    h.deny("pay", &PAIR[..1], X);
    h.commit("dispute", &PAIR[1..], &[1], "");
    h.commit("wind", &[], BOARD, "");
    h.deny("close", &[], BOARD);
    assert_eq!(h.state.escrow, 5);
    h.commit("pay", &PAIR[1..], Y, "");
    h.commit("close", &[], BOARD, "");
    h.commit("form", &[], BOARD, "");
    assert_eq!(h.state.org, 2);
    assert!(h.state.next(&old, 100).is_err());
    let rows = [[2, 0, 4, 6, 1, 4, 0, 9, 8, 1]];
    assert!(h
        .state
        .next(
            &h.request("bind", &rows, &[0, 2, 3, 7, 8, 9], &artifact()),
            100
        )
        .is_err());
}
#[test]
fn incompatible_materials_and_impossible_deadlines() {
    let h = active();
    for (index, field, value) in [
        (1, 4, 2),
        (1, 8, 2),
        (1, 1, 0),
        (1, 0, 0),
        (0, 2, 8),
        (0, 7, 10),
        (1, 9, 0),
    ] {
        let mut pair = PAIR;
        pair[index][field] = value;
        assert!(h
            .state
            .next(&h.request("bind", &pair, START, &artifact()), 100)
            .is_err());
    }
    let mut rows = PAIR;
    rows[0][5] = 2;
    rows[1][5] = 2;
    assert!(h
        .state
        .next(&h.request("reserve", &rows, START, &artifact()), 100)
        .is_err());
    for t in &mut rows {
        t[2] = 7;
        t[3] = 8;
        t[5] = 4;
    }
    assert!(h
        .state
        .next(&h.request("bind", &rows, START, &artifact()), 100)
        .is_err());
}
#[test]
fn resource_and_scope_bounds() {
    let mut h = active();
    for ids in [BOTH, &[0, 1, 2, 2, 7, 8, 9], &[0, 1, 2, 3, 7, 8, 10]] {
        assert!(h
            .state
            .next(&h.request("bind", &PAIR, ids, &artifact()), 100)
            .is_err());
    }
    let signed = h.request("reserve", &PAIR, START, &artifact());
    assert!(h.state.next(&signed, 101).is_err());
    h.commit("reserve", &PAIR, START, &artifact());
    h.deny("start", &PAIR[..1], X);
    h.commit("cancel", &PAIR, BOTH, "");
    h.deny("pay", &PAIR, BOTH);
    let mut next = PAIR;
    for t in &mut next {
        t[0] += 2;
    }
    assert!(h
        .state
        .next(&h.request("bind", &next, START, &artifact()), 100)
        .is_err());
    h.commit("pause", &[], &[7], "");
    h.deny("resume", &[], &[7]);
    h.commit("resume", &[], BOARD, "");
}
#[test]
fn all_claim_interleavings() {
    let mut h = active();
    h.commit("bind", &PAIR, START, &artifact());
    let mut queue = vec![h.state.clone()];
    let mut seen = std::collections::BTreeSet::new();
    let mut denied = 0;
    while let Some(state) = queue.pop() {
        h.state = state;
        if !seen.insert(
            h.state
                .jobs
                .iter()
                .map(|j| j.phase.clone())
                .collect::<Vec<_>>(),
        ) {
            continue;
        }
        let pending = h.state.jobs.iter().filter(|j| j.phase != "paid").count() as u64;
        assert_eq!(h.state.escrow, pending * 5);
        assert_eq!(h.state.cash.iter().sum::<u64>() + h.state.escrow, 300);
        assert_eq!(h.state.cash[2], 28 + (2 - pending) * 4);
        for i in 0..2 {
            for (op, keys) in [
                ("pay", if i == 0 { X } else { Y }),
                ("dispute", &[i][..]),
                ("deliver", &[2, 3, 9][..]),
                ("cancel", if i == 0 { X } else { Y }),
            ] {
                let p = h.request(op, &PAIR[i..=i], keys, "");
                match h.state.next(&p, 100) {
                    Ok(next) => queue.push(next),
                    Err(_) => denied += 1,
                }
            }
        }
    }
    assert_eq!(seen.len(), 16);
    assert_eq!(denied, 80);
}
