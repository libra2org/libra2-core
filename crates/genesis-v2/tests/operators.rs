// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

use ed25519_dalek::{Keypair, Signer};
use genesis_v2::lab::{keypair, operators::*, Agents};

struct Harness {
    state: Book,
    keys: Vec<Keypair>,
}
const ONE: Terms = [0, 0, 0, 0, 0, 0, 12, 6, 1, 9];
const TWO: Terms = [1, 2, 31, 0, 1, 0, 10, 3, 0, 0];
impl Harness {
    fn new() -> Self {
        let (_, mut charter) = Agents::bootstrap(
            [0; 32],
            std::array::from_fn(|_| keypair().public.to_bytes()),
            32,
        );
        let keys: Vec<_> = (0..10).map(|_| keypair()).collect();
        for (j, key) in keys[..6].iter().enumerate() {
            charter.founders[j % 3].roles[j / 3] = key.public.to_bytes();
        }
        charter.policy = policy();
        charter.gate = keys[6].public.to_bytes();
        charter.issuer = keys[7].public.to_bytes();
        let mut rig = Self {
            state: Book::genesis(&charter).unwrap(),
            keys,
        };
        rig.commit("open", &[], &[0, 1, 2], "live");
        rig
    }

    fn request(&self, op: &str, terms: &[Terms], ids: &[usize], extra: &str) -> Packet {
        let cmd = Command(
            "12".repeat(32),
            100,
            self.state.generation,
            self.state.tick,
            op.into(),
            terms.to_vec(),
            extra.into(),
        );
        let message = hash("intent", &cmd).unwrap();
        let proofs = ids
            .iter()
            .map(|i| hex::encode(self.keys[*i].sign(&message).to_bytes()))
            .collect();
        Packet(cmd, proofs, 0)
    }

    fn commit(&mut self, op: &str, terms: &[Terms], ids: &[usize], extra: &str) {
        let p = self.request(op, terms, ids, extra);
        self.state = self.state.next(&p, 1).unwrap();
        assert_eq!(self.state.cash.iter().sum::<u64>() + self.state.escrow, 300);
    }

    fn denied(&self, op: &str, terms: &[Terms], ids: &[usize], extra: &str) {
        assert!(
            self.state
                .next(&self.request(op, terms, ids, extra), 1)
                .is_err(),
            "{op}"
        );
    }

    fn reserve(&mut self) {
        self.commit("reserve", &[ONE], &[0, 1, 2], "");
    }

    fn cut(&mut self) {
        self.commit("cut", &[ONE], &[3], "");
    }

    fn tick(&mut self) {
        self.commit("tick", &[], &[3], "");
    }
}
#[test]
fn disjoint_sets_commute_but_competing_buyers_only_get_one_lane() {
    let mut h = Harness::new();
    let mut forged = TWO;
    forged[2] = 30;
    h.denied("reserve", &[forged], &[1, 2], "");
    let mut richer = TWO;
    richer[4] = 0;
    richer[6] = 12;
    let x = h.request("reserve", &[ONE], &[0, 1, 2], "");
    let y = h.request("reserve", &[TWO], &[1, 2], "");
    let z = h.request("reserve", &[richer], &[1, 2], "");
    let a = h.state.next(&x, 1).unwrap();
    let b = h.state.next(&y, 1).unwrap();
    assert!(a.next(&z, 1).is_err());
    assert!(h.state.next(&z, 1).unwrap().next(&x, 1).is_err());
    assert_eq!(a.next(&y, 1).unwrap().cash, b.next(&x, 1).unwrap().cash);
    h.denied("reserve", &[ONE, richer], &[0, 1, 2], "");
    assert_eq!(h.state.escrow, 0);
    h.state = a.next(&y, 1).unwrap();
    h.commit("cut", &[ONE, TWO], &[3], "");
    h.commit("unknown_B", &[ONE], &[3], "");
    h.commit("finish_B", &[TWO], &[3, 4], "");
    h.commit("apply", &[TWO], &[6], "");
    h.denied("finish_C", &[ONE], &[3, 5], "");
    h.denied("apply", &[TWO], &[6], "");
    assert_eq!(h.state.escrow, 18);
}
#[test]
fn deadlines_close_once_and_no_penalty_for_silence() {
    let mut h = Harness::new();
    h.reserve();
    h.tick();
    h.tick();
    h.denied("cut", &[ONE], &[3], "");
    h.commit("expire_uncut", &[ONE], &[3], "");
    h.denied("expire_uncut", &[ONE], &[3], "");
    let mut reuse = ONE;
    reuse[0] = 1;
    reuse[5] = 2;
    reuse[4] = 3;
    h.denied("reserve", &[reuse], &[0, 1, 2], "");
    reuse[3] = 1;
    h.commit("reserve", &[reuse], &[0, 1, 2], "");
    let mut h = Harness::new();
    h.reserve();
    h.cut();
    h.denied("handoff", &[ONE], &[3], "");
    for _ in 0..3 {
        h.tick();
    }
    h.denied("finish_B", &[ONE], &[3, 4], "");
    h.denied("signed_exit_B", &[ONE], &[1, 3], "");
    h.commit("handoff", &[ONE], &[3], "");
    assert_eq!(h.state.cash[1], 30);
    h.tick();
    h.tick();
    h.denied("finish_C", &[ONE], &[3, 5], "");
    h.commit("expire_cut", &[ONE], &[3], "");
    assert_eq!(h.state.jobs[0].phase, "unfinished");
    assert_eq!(h.state.escrow, 0);
    assert_eq!(h.state.cash, [239, 30, 31]);
}
#[test]
fn generation_and_mandate_do_not_expand_with_new_keys() {
    let mut h = Harness::new();
    h.reserve();
    let old = h.request("cut", &[ONE], &[3], "");
    let next = hex::encode(h.keys[8].public.to_bytes());
    h.denied("rotate", &[], &[1, 8], &format!("1/{next}"));
    h.commit("rotate", &[], &[1, 7, 8], &format!("1/{next}"));
    assert!(h.state.next(&old, 1).is_err());
    h.denied("vote", &[], &[0, 0, 0], "3");
    h.denied("vote", &[], &[0, 8, 2, 9], "3");
    h.denied("emergency", &[], &[7], "");
    h.denied("grant", &[], &[0], "wealth");
    h.commit("vote", &[], &[0, 8, 2], "3");
    h.commit("revoke", &[], &[7], "1/");
    h.cut();
    h.denied("finish_B", &[ONE], &[3, 4], "");
    h.denied("vote", &[], &[0, 8, 2], "6");
    for _ in 0..3 {
        h.tick();
    }
    h.commit("handoff", &[ONE], &[3], "");
    h.commit("finish_C", &[ONE], &[3, 5], "");
    h.denied("finish_C", &[ONE], &[3, 5], "");
    assert_eq!(h.state.cash, [230, 30, 40]);
}
#[test]
fn activation_preserves_close_budget_and_vm_checks_exact_recipient() {
    let mut h = Harness::new();
    let p = h.request("reserve", &[ONE], &[0, 1, 2], "");
    let next = h.state.next(&p, 1).unwrap();
    let args = next.args(&p).unwrap();
    let address = genesis_v2::lab::production::unhex(&h.state.gas[0]).unwrap();
    let before = h.state.profile().unwrap();
    validate(&before, address, &args, 1).unwrap();
    for i in 0..6 {
        let mut damaged = args.clone();
        damaged[i][0] ^= 1;
        assert!(validate(&before, address, &damaged, 1).is_err());
    }
    assert!(validate(&before, [0; 32], &args, 1).is_err());
    assert!(validate(&before, address, &args, 100).is_err());
    h.state.rev = 506;
    h.denied("reserve", &[ONE], &[0, 1, 2], "");
    h.state.rev = 505;
    h.reserve();
    h.denied("vote", &[], &[0, 1, 2], "506");
    h.cut();
    h.commit("unknown_B", &[ONE], &[3], "");
    for _ in 0..3 {
        h.tick();
    }
    h.commit("handoff", &[ONE], &[3], "");
    h.commit("unknown_C", &[ONE], &[3], "");
    h.commit("confirm_C", &[ONE], &[3], "");
    h.commit("apply", &[ONE], &[6], "");
    assert_eq!(h.state.escrow, 0);
}
#[test]
fn no_partial_holds_after_resource_or_capital_failure() {
    let mut h = Harness::new();
    let rows: Vec<_> = (0..6).map(|j| [j, 0, j, 0, j, 0, 12, 6, 1, 9]).collect();
    h.denied("reserve", &rows, &[0, 1, 2], "");
    assert_eq!(h.state.cash, [240, 30, 30]);
    h.commit("reserve", &rows[..5], &[0, 1, 2], "");
    assert_eq!(h.state.cash[1], 0);
    h.denied("reserve", &rows[5..], &[0, 1, 2], "");
    h.tick();
    h.tick();
    h.commit("expire_uncut", &rows[..5], &[3], "");
    assert_eq!(h.state.escrow, 0);
}
