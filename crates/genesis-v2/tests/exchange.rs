// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

use ed25519_dalek::{Keypair, Signer};
use genesis_v2::lab::{exchange::*, keypair, Agents};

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
            "open",
            &[],
            &[0, 1, 2, 10],
            &format!("live/{}", serde_json::to_string(&extra).unwrap()),
        );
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
            self.state.rev,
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

    fn cut(&mut self) {
        self.commit("reserve", &[ONE], &[0, 1, 2], "");
        self.commit("cut", &[ONE], &[3, 4, 9], "");
    }
    fn proof(&self, op: &str, span: [u16; 4], ids: &[usize]) -> Packet {
        let mut packet = self.request(op, &[ONE], ids, &serde_json::to_string(&span).unwrap());
        for source in [3, 9] {
            let negative = op == "handoff" || (op == "incident_B" && source == 9);
            let end = if op == "incident_B" && negative {
                [0, 3, 0, 1]
            } else {
                span
            };
            let tag = if negative {
                "drained-fence"
            } else {
                "finished-part"
            };
            let h = hash(
                "journal",
                &(
                    &self.state.deployment,
                    &self.state.charter,
                    tag,
                    [ONE],
                    [&self.state.jobs[0].permits[..1]],
                    end,
                ),
            )
            .unwrap();
            packet
                .1
                .push(hex::encode(self.keys[source].sign(&h).to_bytes()));
        }
        packet
    }
}
#[test]
fn absence_needs_two_complete_independent_intervals() {
    let mut h = Harness::new();
    h.cut();
    h.denied("tick", &[], &[3], "3");
    h.commit("tick", &[], &[8], "3");
    h.denied("handoff", &[ONE], &[3, 5, 9], "[0,3,0,1]");
    for interval in [
        [0, 2, 0, 1],
        [1, 3, 0, 1],
        [0, 3, 1, 1],
        [0, 3, 0, 2],
        [0, 4, 0, 1],
    ] {
        assert!(h
            .state
            .next(&h.proof("handoff", interval, &[3, 5, 9]), 1)
            .is_err());
    }
    let p = h.proof("handoff", [0, 3, 0, 1], &[3, 5, 9]);
    let mut copied = p.clone();
    copied.1[4] = copied.1[3].clone();
    assert!(h.state.next(&copied, 1).is_err());
    let mut foreign = Harness::new();
    foreign.cut();
    foreign.commit("tick", &[], &[8], "3");
    assert!(foreign.state.next(&p, 1).is_err());
    h.state = h.state.next(&p, 1).unwrap();
    assert_eq!(h.state.escrow, 12);
    assert!(h
        .state
        .next(&h.proof("finish_B", [0, 0, 0, 1], &[3, 9]), 1)
        .is_err());
}
#[test]
fn late_confirmation_reuses_old_fact_and_records_incident() {
    let mut h = Harness::new();
    h.cut();
    let earlier = h.proof("finish_B", [0, 0, 0, 1], &[3, 9]);
    h.commit("tick", &[], &[8], "2");
    let next = hex::encode(h.keys[14].public.to_bytes());
    h.commit("rotate", &[], &[1, 7, 14], &format!("1/{next}"));
    assert!(h.state.next(&earlier, 1).is_err());
    h.commit("tick", &[], &[8], "3");
    assert!(h
        .state
        .next(&h.proof("finish_B", [0, 2, 0, 1], &[3, 9]), 1)
        .is_err());
    let late = h.proof("finish_B", [0, 0, 0, 1], &[3, 9]);
    assert_eq!(earlier.1[2..], late.1[2..]);
    h.state = h.state.next(&late, 1).unwrap();
    assert!(h.state.next(&late, 1).is_err());
    h.commit("apply", &[ONE], &[6], "");
    h.denied("apply", &[ONE], &[6], "");
    let settled = h.state.cash.clone();
    h.state = h
        .state
        .next(&h.proof("incident_B", [0, 0, 0, 1], &[]), 1)
        .unwrap();
    assert!(h.state.jobs[0].incident);
    assert_eq!(settled, h.state.cash);
    let mut other = TWO;
    other[4] = 0;
    other[5] = 5;
    h.keys.swap(1, 14);
    h.denied("reserve", &[other], &[1, 2], "");
    other[4] = 1;
    h.commit("reserve", &[other], &[1, 2], "");
}
#[test]
fn no_alias_or_vote_for_fourth_owner() {
    let mut h = Harness::new();
    assert_eq!(h.state.cash, [240, 30, 15, 15]);
    h.denied("vote", &[], &[0, 1, 10], "1");
    h.denied("tick", &[], &[10], "1");
    let mut d = ONE;
    d[4] = 16;
    h.denied("reserve", &[d], &[0, 1, 2], "");
    h.commit("reserve", &[d], &[0, 1, 10], "");
    h.denied("reserve", &[ONE], &[0, 1, 2], "");
    h.denied("cut", &[d], &[3, 9], "");
    h.commit("revoke", &[], &[7], "3/");
    h.denied("vote", &[], &[1, 2, 10], "3");
}
#[test]
fn exact_expiry_never_restores_cut_stock() {
    let mut h = Harness::new();
    h.cut();
    h.commit("tick", &[], &[8], "3");
    h.commit("tick", &[], &[8], "2");
    assert!(h
        .state
        .next(&h.proof("finish_B", [0, 3, 0, 1], &[3, 9]), 1)
        .is_err());
    h.state = h
        .state
        .next(&h.proof("handoff", [0, 3, 0, 1], &[3, 9]), 1)
        .unwrap();
    assert_eq!(h.state.escrow, 0);
    assert_eq!(h.state.jobs[0].phase, "unfinished");
    let mut t = ONE;
    t[0] = 2;
    t[3] = 1;
    t[5] = 5;
    h.denied("reserve", &[t], &[0, 1, 2], "");
}

#[test]
fn install_whole_calendar_or_nothing() {
    let mut h = Harness::new();
    h.commit("admit", &[], &[7, 10, 12], "");
    h.denied("admit", &[], &[7, 10, 12], "");
    let rows: Vec<_> = (0..4)
        .map(|i| [i, 0, i, 0, i + (i / 2) * 16, 0, 12, 6, 1, 9])
        .collect();
    h.commit("reserve", &rows, &[0, 1, 2, 10], "");
    let jobs = [rows[0], rows[2]];
    let pair = "[[3,2,3,8],[3,3,2,9]]";
    let actors = [0, 2, 10];
    let pkt = h.request("swap", &jobs, &actors, pair);
    let before = h.state.clone();
    for bad in [
        "[[3,2,3,8]]",
        "[[3,2,3,8],[3,3,2,10]]",
        "[[3,2,3,8],[2,3,2,9]]",
        "[[3,2,3,8],[3,2,3,8]]",
    ] {
        h.denied("swap", &jobs, &actors, bad);
        assert_eq!(before, h.state);
    }
    h.denied("swap", &rows[..1], &actors, "[[3,2,3,8]]");
    h.denied("swap", &jobs, &[0, 10], pair);
    h.denied("swap", &jobs, &[0, 2, 12], pair);
    h.denied("swap", &[jobs[0], jobs[0]], &actors, pair);
    let rival = h.request("swap", &jobs[..1], &[0, 2, 12], "[[3,2,4,7]]");
    assert!(h.state.next(&rival, 1).is_ok());
    h.state = h.state.next(&pkt, 1).unwrap();
    assert_eq!(h.state.escrow, before.escrow);
    assert_eq!(h.state.cash, before.cash);
    assert!(h.state.next(&rival, 1).is_err());
    assert!(h.state.next(&pkt, 1).is_err());
    h.denied("cancel", &rows[..1], &[0, 1, 2], "");
    h.commit("cancel", &rows[..1], &[0, 1, 10], "");
    h.denied("vote", &[], &[0, 1, 12], "5");
    h.denied("tick", &[], &[12], "2");
    h.denied(
        "commission",
        &[[12, 0, 12, 0, 12, 0, 13, 6, 1, 9]],
        &[0, 1, 2, 3, 4, 9],
        "",
    );
}
#[test]
fn reverse_conflict_freezes_and_cannot_pay() {
    for reverse in [false, true] {
        let mut h = Harness::new();
        h.cut();
        h.commit("tick", &[], &[8], "3");
        let positive = h.proof("finish_B", [0, 0, 0, 1], &[3, 9]);
        let negative = h.proof("handoff", [0, 3, 0, 1], &[3, 5, 9]);
        let op = if reverse {
            "incident_reverse_B"
        } else {
            "incident_B"
        };
        let mut p = h.request(op, &[ONE], &[], "[0,0,0,1]");
        p.1 = if reverse {
            vec![negative.1[3].clone(), positive.1[3].clone()]
        } else {
            vec![positive.1[2].clone(), negative.1[4].clone()]
        };
        h.state = h.state.next(&p, 1).unwrap();
        assert!(h.state.jobs[0].incident);
        assert_eq!(h.state.escrow, 18);
        assert!(h
            .state
            .next(&h.proof("finish_B", [0, 0, 0, 1], &[3, 9]), 1)
            .is_err());
    }
}
#[test]
fn combined_consent_is_not_implicit() {
    let mut h = Harness::new();
    h.denied("commission", &[ONE], &[0, 1, 2, 3, 9], "");
    let pkt = h.request("commission", &[ONE], &[0, 1, 2, 3, 4, 9], "");
    assert!(h.state.next(&pkt, 100).is_err());
    let mut foreign = pkt.clone();
    foreign.0 .0 = "ff".repeat(32);
    assert!(h.state.next(&foreign, 1).is_err());
    h.state = h.state.next(&pkt, 1).unwrap();
    h.commit("tick", &[], &[8], "3");
    assert!(h
        .state
        .next(&h.proof("rescue", [0, 3, 0, 1], &[0, 3, 9, 10, 11, 12]), 1)
        .is_err());
    assert_eq!(h.state.escrow, 18);
}
