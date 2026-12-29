// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

use ed25519_dalek::{Keypair, Signer};
use genesis_v2::lab::{enterprise::*, keypair, Agents};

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
            "propose",
            &[],
            &[0, 1, 2, 10],
            &serde_json::to_string(&extra).unwrap(),
        );
        rig.commit("negotiate", &[], &[10, 12], "");
        rig.commit("ratify", &[], &[0, 1, 2, 7, 8, 12], "");
        rig.commit("admit", &[], BOARD, "");
        rig.commit("activate", &[], BOARD, "");
        assert_eq!(rig.state.cash, [180, 32, 15, 15, 10, 16, 16, 16]);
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
const BOARD: &[usize] = &[1, 7, 8];
const ORDER: &[usize] = &[0, 1, 2, 7, 8, 12];
const CLAIM: &[usize] = &[0, 1, 2, 3, 6, 7, 8, 9];
const REPLACE: &[usize] = &[0, 1, 3, 9, 10];
const T: Terms = [0, 12, 6, 2];

#[test]
fn ceilings_and_separation() {
    let c = Harness::new();
    for ids in [
        &[0, 1, 2, 7, 8, 7][..],
        &[0, 1, 2, 7, 8],
        &[0, 1, 2, 7, 8, 10],
        &[0, 1, 2, 7, 8, 12, 12],
    ] {
        c.deny("reserve", &[T], ids);
    }
    for t in [
        [0, 19, 6, 2],
        [64, 12, 6, 2],
        [0, 12, 11, 2],
        [0, 12, 6, 5],
        [0, 18, 10, 2],
    ] {
        c.deny("reserve", &[t], ORDER);
    }
    for op in [
        "amend", "vote", "withdraw", "delegate", "close", "ratify", "renew",
    ] {
        c.deny(op, &[], BOARD);
    }
    let mut p = c.request("reserve", &[T], ORDER, "");
    assert!(c.state.next(&p, 101).is_err());
    p.0 .2[0] += 1;
    assert!(c.state.next(&p, 100).is_err());
    p.2 = 255;
    assert!(c.state.next(&p, 100).is_err());
}
#[test]
fn ambiguity_survives_shutdown() {
    let mut c = Harness::new();
    c.commit("authorize", &[T], ORDER, "");
    c.commit("uncertain", &[T], &[3, 9], "");
    c.deny("resume", &[], BOARD);
    c.commit("wind", &[], BOARD, "");
    c.deny("transfer", &[T], REPLACE);
    c.deny("expire", &[T], &[0, 1, 3, 9]);
    c.deny("close", &[], BOARD);
    assert_eq!(c.state.escrow, 22);
    c.commit("complete", &[T], CLAIM, &"aa".repeat(32));
    let racing = c.request("close", &[], BOARD, "");
    c.commit("close", &[], BOARD, "");
    assert!(c.state.next(&racing, 100).is_err());
    assert_eq!(c.state.cash, [168, 43, 21, 15, 11, 21, 21, 0]);
    c.deny("resume", &[], BOARD);
    c.deny("settle", &[T], &[0, 1]);
}
#[test]
fn missing_owner_can_expire_but_never_recover_earned_premium() {
    let mut c = Harness::new();
    c.commit("reserve", &[T], ORDER, "");
    c.commit("pause_g", &[], &[8], "");
    c.commit("wind", &[], BOARD, "");
    for _ in 0..2 {
        c.deny("expire", &[T], &[0, 1, 3, 9]);
        c.commit("advance", &[], BOARD, "");
    }
    c.commit("expire", &[T], &[0, 1, 3, 9], "");
    assert_eq!(c.state.cash, [180, 32, 15, 15, 11, 16, 16, 15]);
    c.commit("close", &[], BOARD, "");
}
#[test]
fn atomic_disjoint_basket_and_duplicate_rejection() {
    let mut c = Harness::new();
    for i in 0..2 {
        let t = [i, 18, 6, 2];
        c.commit("authorize", &[t], ORDER, "");
        c.commit("complete", &[t], CLAIM, &"ab".repeat(32));
    }
    let rows = [[2, 12, 6, 2], [3, 12, 6, 3]];
    let both = &[0, 1, 2, 7, 8, 10, 12];
    c.deny("reserve", &[rows[0], rows[0]], both);
    c.deny("reserve", &[rows[0], [3, 12, 6, 2]], ORDER);
    c.commit("reserve", &rows, both, "");
    c.deny("transfer", &rows[..1], REPLACE);
    c.commit("cancel", &rows, &[0, 1, 2, 3, 9, 10], "");
    assert_eq!(c.state.escrow, 0);
}
