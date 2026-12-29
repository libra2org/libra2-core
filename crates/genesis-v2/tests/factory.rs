// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

use ed25519_dalek::{Keypair, Signer};
use genesis_v2::{
    lab::{factory::*, keypair},
    Charter, Identity, Status,
};

fn pk(k: &Keypair) -> String {
    hex::encode(k.public.to_bytes())
}
fn sign(k: &Keypair, h: &[u8; 32]) -> String {
    hex::encode(k.sign(h).to_bytes())
}
struct Lab {
    state: Book,
    buy: Vec<Keypair>,
    work: Vec<Keypair>,
    issuer: Keypair,
}
impl Lab {
    fn new() -> Self {
        let buy: Vec<_> = (0..12).map(|_| keypair()).collect();
        let work: Vec<_> = (0..12).map(|_| keypair()).collect();
        let issuer = keypair();
        let c = Charter {
            nonce: [9; 32],
            policy: policy(),
            gate: [0; 32],
            issuer: issuer.public.to_bytes(),
            lab: true,
            max_orders: 32,
            founders: std::array::from_fn(|i| Identity {
                roles: [
                    buy[i].public.to_bytes(),
                    work[i].public.to_bytes(),
                    keypair().public.to_bytes(),
                ],
                measurement: policy(),
                status: Status::Active,
                generation: 0,
                until: 512,
            }),
            seats: std::array::from_fn(|_| keypair().public.to_bytes()),
        };
        let mut d = Self {
            state: Book::genesis(&c).unwrap(),
            buy,
            work,
            issuer,
        };
        let dep = "fa".repeat(32);
        let cmd = Command(dep.clone(), 1, 0, 0, 0, 100, Action::Activate(dep));
        let h = hash("intent", &cmd).unwrap();
        let p = Packet(cmd, d.buy.iter().take(3).map(|k| sign(k, &h)).collect());
        d.commit(p, 1);
        d
    }
    fn cmd(&self, i: usize, act: Action) -> Command {
        Command(
            self.state.deployment.clone(),
            self.state.rev + 1,
            i as u8,
            self.state.members[i].generation,
            0,
            100,
            act,
        )
    }
    fn authorize(cmd: Command, keys: &[&Keypair]) -> Packet {
        let h = hash("intent", &cmd).unwrap();
        Packet(cmd, keys.iter().map(|k| sign(k, &h)).collect())
    }
    fn commit(&mut self, r: Packet, now: u64) {
        let m = self.state.next(&r, now).unwrap();
        let pre = self.state.profile().unwrap();
        let args = m.args(&r).unwrap();
        validate(&pre, unhex(&self.state.gas[0]).unwrap(), &args, now).unwrap();
        assert_eq!(m.cash.iter().sum::<u64>() + m.escrow, 300);
        self.state = m;
    }
    fn open(&self, b: usize, s: usize, id: u16, price: u64) -> (Packet, Task, Plan, String) {
        let t = Task(16 + id, 16, vec![[0, 4, 4, 0, 0], [1, 3, 4, 0, 0]]);
        let initial = vec![[0, 0, 0, 0, 0], [1, 1, 0, 0, 0]];
        let valid = vec![[0, 0, 0, 0, 0], [1, 0, 4, 0, 0]];
        let q = Quote(
            self.state.deployment.clone(),
            SERVICE.into(),
            format!("{id:064x}"),
            b as u8,
            s as u8,
            self.state.members[s].generation,
            hex::encode(hash("task", &t).unwrap()),
            2,
            1,
            price,
            100,
            0,
        );
        let qh = hash("quote", &q).unwrap();
        let sig = sign(&self.work[s], &qh);
        (
            Self::authorize(
                self.cmd(b, Action::Open(q, sig, t.clone(), initial)),
                &[&self.buy[b]],
            ),
            t,
            valid,
            hex::encode(qh),
        )
    }
    fn sale(&mut self, b: usize, s: usize, id: u16, price: u64) {
        let (p, t, l, h) = self.open(b, s, id, price);
        self.commit(p, 1);
        let r = Self::authorize(self.cmd(s, Action::Deliver(h, t, l)), &[&self.work[s]]);
        self.commit(r, 2);
    }
}
#[test]
fn competing_acceptances_geometry_expiry_and_replay() {
    let mut d = Lab::new();
    let (p, t, l, h) = d.open(0, 1, 1, 3);
    let other = d.open(0, 2, 1, 2).0;
    let mut foreign = p.clone();
    foreign.0 .0 = "bb".repeat(32);
    assert!(d.state.next(&foreign, 1).is_err());
    let mut altered = p.clone();
    if let Action::Open(q, ..) = &mut altered.0 .6 {
        q.9 += 1;
    }
    assert!(d.state.next(&altered, 1).is_err());
    d.commit(p.clone(), 1);
    for r in [&other, &p] {
        assert!(d.state.next(r, 2).is_err());
    }
    let mut invalid = l.clone();
    invalid[1][2] = 3;
    let mut wrong = t.clone();
    wrong.0 += 2;
    for v in [
        Action::Deliver(h.clone(), t.clone(), invalid),
        Action::Deliver(h.clone(), wrong, l.clone()),
    ] {
        assert!(d
            .state
            .next(&Lab::authorize(d.cmd(1, v), &[&d.work[1]]), 4)
            .is_err());
    }
    let sale = Lab::authorize(d.cmd(1, Action::Deliver(h.clone(), t, l)), &[&d.work[1]]);
    let mut refund = d.cmd(2, Action::Expire(h));
    refund.5 = 200;
    let refund = Lab::authorize(refund, &[&d.buy[2]]);
    for n in [99, 100, 101] {
        let a = d.state.next(&sale, n);
        let b = d.state.next(&refund, n);
        assert_eq!(a.is_ok(), n < 100);
        assert_eq!(b.is_ok(), n >= 100);
        let closed = a.or(b).unwrap();
        for r in [&sale, &refund] {
            assert!(closed.next(r, n).is_err());
        }
    }
}
#[test]
fn rotation_carries_live_rights_and_rejects_old_generation() {
    let mut d = Lab::new();
    let (p, t, l, h) = d.open(0, 1, 7, 5);
    d.commit(p, 1);
    let lost = d.work[1].to_bytes();
    for i in [0, 1] {
        let (a, b) = (keypair(), keypair());
        let cmd = d.cmd(i, Action::Rotate(pk(&a), pk(&b)));
        let conflict = Lab::authorize(
            d.cmd(i, Action::Rotate(pk(&keypair()), pk(&keypair()))),
            &[&d.buy[i]],
        );
        let good = Lab::authorize(cmd, &[&d.buy[i], &d.issuer, &a, &b]);
        d.commit(good, 2);
        assert!(d.state.next(&conflict, 2).is_err());
        d.work[i] = b;
        d.buy[i] = a;
    }
    let deliver = d.cmd(1, Action::Deliver(h, t, l));
    let invalid = Lab::authorize(deliver.clone(), &[&Keypair::from_bytes(&lost).unwrap()]);
    assert!(d.state.next(&invalid, 2).is_err());
    d.commit(Lab::authorize(deliver, &[&d.work[1]]), 3);
    assert_eq!(d.state.cash, [295, 5, 0]);
    assert_eq!(d.state.members[0].spent, 5);
    assert!(d.state.next(&d.open(0, 1, 7, 5).0, 3).is_err());
}
#[test]
fn lost_key_does_not_create_a_rescuer() {
    let mut d = Lab::new();
    let (p, t, l, h) = d.open(0, 1, 8, 5);
    d.commit(p, 1);
    let revoke = Lab::authorize(
        d.cmd(1, Action::Status(1, 512, "revoked".into())),
        &[&d.issuer],
    );
    d.commit(revoke, 2);
    let fake = Lab::authorize(d.cmd(1, Action::Deliver(h.clone(), t, l)), &[&d.issuer]);
    assert!(d.state.next(&fake, 3).is_err());
    let renew = Lab::authorize(
        d.cmd(1, Action::Status(1, 512, "active".into())),
        &[&d.issuer, &d.buy[1]],
    );
    assert!(d.state.next(&renew, 3).is_err());
    let mut refund = d.cmd(2, Action::Expire(h));
    refund.5 = 105;
    d.commit(Lab::authorize(refund, &[&d.buy[2]]), 100);
    assert_eq!(d.state.cash, [300, 0, 0]);
}
#[test]
fn wealth_and_eight_descendants_still_have_one_delegate() {
    let mut d = Lab::new();
    let mut parent = 1;
    for j in 0..8 {
        for k in 1..=3 {
            d.sale(0, parent, 4 * j + k, 8);
        }
        d.sale(parent, 2, 4 * j + 4, 1);
        let n = d.state.members.len();
        let admission = Lab::authorize(
            d.cmd(parent, Action::Child(pk(&d.buy[n]), pk(&d.work[n]))),
            &[&d.buy[parent], &d.issuer, &d.buy[n], &d.work[n]],
        );
        d.commit(admission, 3);
        parent = n;
    }
    assert_eq!(d.state.consumed.len(), 32);
    assert_eq!(
        d.state
            .members
            .iter()
            .enumerate()
            .filter(|(_, m)| m.root == 1)
            .map(|(i, _)| d.state.cash[i])
            .sum::<u64>(),
        184
    );
    assert!(d.state.next(&d.open(0, parent, 33, 1).0, 3).is_err());
    let seats = d.state.delegates;
    for (i, a) in [
        (parent, Action::Delegate(1)),
        (1, Action::Delegate(0)),
        (parent, Action::Vote(1)),
        (1, Action::Child(pk(&keypair()), pk(&keypair()))),
    ] {
        assert!(d
            .state
            .next(&Lab::authorize(d.cmd(i, a), &[&d.buy[i]]), 4)
            .is_err());
    }
    assert_eq!(d.state.delegates, seats);
    let p = Lab::authorize(d.cmd(1, Action::Delegate(parent as u8)), &[&d.buy[1]]);
    d.commit(p, 5);
    let vote = d.cmd(0, Action::Vote(1));
    assert!(d
        .state
        .next(
            &Lab::authorize(vote.clone(), &[&d.buy[1], &d.buy[parent], &d.buy[3]]),
            6
        )
        .is_err());
    d.commit(
        Lab::authorize(vote, &[&d.buy[0], &d.buy[parent], &d.buy[2]]),
        6,
    );
    assert_eq!(d.state.delegates, [0, parent as u8, 2]);
}
#[test]
fn mandate_limits() {
    let mut d = Lab::new();
    assert!(d.state.next(&d.open(1, 2, 9, 2).0, 4).is_err());
    assert!(d.state.next(&d.open(0, 1, 9, 9).0, 4).is_err());
    let mut outside = d.open(0, 1, 9, 2).0 .0;
    if let Action::Open(q, s, ..) = &mut outside.6 {
        q.1 = "sheet.layout.v2".into();
        *s = sign(&d.work[1], &hash("quote", q).unwrap());
    }
    assert!(d
        .state
        .next(&Lab::authorize(outside, &[&d.buy[0]]), 4)
        .is_err());
    let p = d.open(0, 1, 1, 1).0;
    let mut args = d.state.next(&p, 1).unwrap().args(&p).unwrap();
    args[5] = bcs::to_bytes(&2u64).unwrap();
    assert!(validate(
        &d.state.profile().unwrap(),
        unhex(&d.state.gas[0]).unwrap(),
        &args,
        1
    )
    .is_err());
    let status = Lab::authorize(
        d.cmd(1, Action::Status(1, 2, "active".into())),
        &[&d.issuer, &d.buy[1]],
    );
    d.commit(status, 2);
    assert!(d.state.next(&d.open(0, 1, 2, 3).0, 3).is_err());
}

#[test]
fn signed_command_is_bound_even_with_identical_members_and_sequence() {
    let d = Lab::new();
    let (r, ..) = d.open(0, 1, 10, 2);
    let mut other = d.state.clone();
    other.deployment = "72".repeat(32);
    assert!(d.state.next(&r, 1).is_ok());
    assert_eq!(other.next(&r, 1).unwrap_err().to_string(), "deployment");
    // A sponsor cannot retarget a genuine quote by replacing its outer envelope.
    let mut retargeted = r.0.clone();
    retargeted.0 = other.deployment.clone();
    let signed = Lab::authorize(retargeted, &[&d.buy[0]]);
    assert!(other.next(&signed, 1).is_err());
    let args = d.state.next(&r, 1).unwrap().args(&r).unwrap();
    assert!(validate(
        &d.state.profile().unwrap(),
        unhex(&d.state.gas[2]).unwrap(),
        &args,
        1
    )
    .is_err());
}

#[test]
fn issuer_revocation_invalidates_an_unaccepted_bid() {
    let mut d = Lab::new();
    let (mut r, ..) = d.open(0, 1, 3, 1);
    let revoke = Lab::authorize(
        d.cmd(1, Action::Status(1, 512, "revoked".into())),
        &[&d.issuer],
    );
    d.commit(revoke, 2);
    r.0 .1 += 1;
    let acceptance = Lab::authorize(r.0, &[&d.buy[0]]);
    assert_eq!(
        d.state.next(&acceptance, 3).unwrap_err().to_string(),
        "mandate"
    );
    assert_eq!(d.state.cash, vec![300, 0, 0]);
}

#[test]
fn replay_quota_and_planner_limits_survive_role_changes() {
    let mut d = Lab::new();
    let (r, ..) = d.open(0, 1, 4, 1);
    // Boundary states isolate the limits that cannot be reached within 32 obligations.
    let mut bounded = d.state.clone();
    bounded.members[0].calls = 500;
    assert_eq!(bounded.next(&r, 1).unwrap_err().to_string(), "quota");
    bounded = d.state.clone();
    bounded.members[0].spent = 1350;
    assert_eq!(bounded.next(&r, 1).unwrap_err().to_string(), "budget");
    let mut bogus = r.0.clone();
    if let Action::Open(q, sig, ..) = &mut bogus.6 {
        q.11 = 3;
        *sig = sign(&d.work[1], &hash("quote", q).unwrap());
    }
    assert!(d
        .state
        .next(&Lab::authorize(bogus, &[&d.buy[0]]), 2)
        .is_err());
    d.commit(r, 1);
    let quote = d.state.active.clone().unwrap();
    let mut refund = d.cmd(
        2,
        Action::Expire(hex::encode(hash("quote", &quote).unwrap())),
    );
    refund.5 = 150;
    d.commit(Lab::authorize(refund, &[&d.buy[2]]), 100);
    assert_eq!(d.state.members[0].spent, 1);
    assert_eq!(d.state.cash[0], 300);
    let mut repeated = d.open(0, 1, 4, 1).0 .0;
    repeated.5 = 180;
    if let Action::Open(q, sig, ..) = &mut repeated.6 {
        q.10 = 180;
        *sig = sign(&d.work[1], &hash("quote", q).unwrap());
    }
    assert_eq!(
        d.state
            .next(&Lab::authorize(repeated, &[&d.buy[0]]), 101)
            .unwrap_err()
            .to_string(),
        "terms"
    );
}
