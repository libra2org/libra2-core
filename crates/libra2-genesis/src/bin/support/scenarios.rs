// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

use super::*;
struct Trial {
    actors: [Keys; 3],
    start: Market,
    anchor: Anchor,
}
impl Trial {
    fn new() -> Self {
        let actors = std::array::from_fn(|_| Keys {
            buy: keypair(),
            work: keypair(),
            gas: KeyGen::from_os_rng().generate_ed25519_private_key(),
        });
        let c = Charter {
            nonce: keypair().public.to_bytes(),
            policy: policy(),
            issuer: [0; 32],
            gate: [0; 32],
            founders: actors.each_ref().map(Keys::identity),
            seats: std::array::from_fn(|_| keypair().public.to_bytes()),
            lab: true,
            max_orders: 8,
        };
        let anchor = Anchor {
            chain: 4,
            genesis: [9; 32],
            waypoint: format!("0:{}", "ab".repeat(32)),
            unique: c.nonce,
            policy: policy(),
            charter: digest(&c),
        };
        Self {
            actors,
            start: Market::genesis(c, false).unwrap(),
            anchor,
        }
    }

    fn sign(&self, m: &Market, id: u8, action: Action) -> Signed {
        let intent = m.intent(id, action).unwrap();
        let mut keys = vec![];
        if matches!(intent.action, Action::Activate(_)) {
            keys.extend(self.actors.iter().map(|a| &a.buy));
        } else {
            let k = &self.actors[id as usize];
            keys.push(if intent.role == 0 { &k.buy } else { &k.work });
        }
        let signatures = keys
            .iter()
            .map(|k| k.sign(&intent.message()).to_bytes().to_vec())
            .collect();
        Signed { intent, signatures }
    }

    fn boot(&self) -> Market {
        self.start
            .next(
                &self.sign(&self.start, 0, Action::Activate(self.anchor.clone())),
                1,
            )
            .unwrap()
    }

    fn terms(&self) -> Terms {
        Terms {
            buyer: 0,
            seller: 1,
            service: 1,
            price: 9,
            artifact: vec![7],
            expected: [0; 32],
            size: 1,
            deadline: 100,
        }
    }

    fn claimed(&self) -> (Market, Key) {
        let before = self.boot();
        let terms = self.terms();
        let job = terms.id(self.anchor.id());
        let open = before
            .next(&self.sign(&before, 0, Action::Reserve(terms)), 10)
            .unwrap();
        let claim = self.sign(&open, 1, Action::Claim(job));
        let claimed = open.next(&claim, 15).unwrap();
        assert!(claimed.next(&claim, 17).is_err());
        (claimed, job)
    }
}
#[test]
fn only_waypoint_changed() {
    let t = Trial::new();
    let m = t.boot();
    let r = t.sign(&m, 0, Action::Reserve(t.terms()));
    assert!(m.next(&r, 10).is_ok());
    let mut pin = t.anchor.clone();
    pin.waypoint = format!("0:{}", "cd".repeat(32));
    let b = t
        .start
        .next(&t.sign(&t.start, 0, Action::Activate(pin)), 1)
        .unwrap();
    assert_eq!(b.next(&r, 10).unwrap_err().to_string(), "deployment");
    assert!(b
        .next(&t.sign(&b, 0, Action::Reserve(t.terms())), 10)
        .is_ok());
    let mut stale = r;
    stale.intent.deployment = [0; 32];
    assert!(m.next(&stale, 10).is_err());
}
#[test]
fn no_legacy_or_partial_activation() {
    let t = Trial::new();
    assert!(t.start.intent(0, Action::Reserve(t.terms())).is_err());
    let mut req = t.sign(&t.start, 0, Action::Activate(t.anchor.clone()));
    req.signatures.pop();
    assert!(t.start.next(&req, 1).is_err());
    let m = t.boot();
    assert!(m
        .next(&t.sign(&m, 0, Action::Activate(t.anchor.clone())), 10)
        .is_err());
    assert!(validate(&m.profile().unwrap(), [0; 32], &[vec![]], 2).is_err());
}
#[test]
fn exclusive_delivery_and_inclusive_expiry() {
    let t = Trial::new();
    let (m, id) = t.claimed();
    let delivery = t.sign(&m, 1, Action::Deliver(id, false));
    let expiry = t.sign(&m, 2, Action::Expire(id));
    for time in [99, 100, 101] {
        let paid = m.next(&delivery, time);
        let refund = m.next(&expiry, time);
        assert_eq!(paid.is_ok(), time < 100);
        assert_eq!(refund.is_ok(), time >= 100);
        let closed = paid.or(refund).unwrap();
        assert_eq!(
            closed.cash,
            if time < 100 { [291, 9, 0] } else { [300, 0, 0] }
        );
        assert!(closed.next(&delivery, 102).is_err() && closed.next(&expiry, 102).is_err());
    }
}
#[test]
fn signer_role_generation_gas_and_conflict() {
    let t = Trial::new();
    let (m, id) = t.claimed();
    let right = t.sign(&m, 1, Action::Deliver(id, false));
    let post = m.next(&right, 17).unwrap();
    let args = post.args(&right).unwrap();
    assert!(validate(
        &m.profile().unwrap(),
        t.actors[1].identity().roles[2],
        &args,
        18
    )
    .is_ok());
    assert!(validate(
        &m.profile().unwrap(),
        t.actors[0].identity().roles[2],
        &args,
        18
    )
    .is_err());
    for r in [
        t.sign(&m, 1, Action::Deliver(id, true)),
        t.sign(&m, 2, Action::Deliver(id, false)),
        t.sign(&m, 1, Action::Deliver([1; 32], false)),
    ] {
        assert!(m.next(&r, 17).is_err());
    }
    let mut altered = m.clone();
    altered.charter.founders[1].status = Status::Revoked;
    assert!(altered
        .next(&t.sign(&altered, 1, Action::Deliver(id, false)), 17)
        .is_err());
    altered.charter.founders[1].generation = 1;
    assert!(altered.next(&right, 17).is_err());
}
#[test]
fn hardware_denies_unattested_and_stale_admission() {
    let t = Trial::new();
    let mut c = t.start.charter;
    assert!(Market::genesis(c.clone(), true).is_err());
    c.lab = false;
    assert!(Market::genesis(c.clone(), true).is_err());
    c.lab = true;
    for case in 0..5 {
        let mut x = c.clone();
        match case {
            0 => x.founders[1].until = 0,
            1 => x.founders[1].measurement = [0; 32],
            2 => x.founders[1].status = Status::Revoked,
            3 => x.founders[1].roles = x.founders[0].roles,
            _ => x.founders[0].generation = 2,
        }
        assert!(Market::genesis(x.clone(), true).is_err());
        assert!(Market::genesis(x, false).is_err());
    }
}
#[test]
fn mandate_rejects_redirect_and_preserves_quota() {
    let t = Trial::new();
    let m = t.boot();
    let mut goal = Goal {
        service: 1,
        artifact: vec![7],
        expected: [0; 32],
        size: 1,
        local_cost: 11,
        budget: 9,
    };
    let planned = choose(&m, 0, &goal, 3).unwrap();
    assert!(planned.is_some());
    let mut altered = t.terms();
    altered.seller = 2;
    assert_ne!(planned, Some(Action::Reserve(altered.clone())));
    assert!(m.next(&t.sign(&m, 0, Action::Reserve(altered)), 3).is_err());
    goal.budget = 8;
    assert!(choose(&m, 0, &goal, 3).unwrap().is_none());
    goal.budget = 9;
    goal.local_cost = 4;
    assert!(choose(&m, 0, &goal, 3).unwrap().is_none());
    goal.local_cost = 11;
    goal.service = 3;
    assert!(choose(&m, 0, &goal, 3).unwrap().is_none());
    let (m, id) = t.claimed();
    let done = m
        .next(&t.sign(&m, 1, Action::Deliver(id, false)), 16)
        .unwrap();
    let restored: Market = bcs::from_bytes(&bcs::to_bytes(&done).unwrap()).unwrap();
    assert!(restored
        .next(&t.sign(&restored, 0, Action::Reserve(t.terms())), 18)
        .is_err());
}

#[test]
fn stale_outbox_and_redirected_effect_cannot_commit() {
    let t = Trial::new();
    let m = t.boot();
    let r = t.sign(&m, 0, Action::Reserve(t.terms()));
    let open = m.next(&r, 12).unwrap();
    let mut substituted = open.clone();
    substituted.cash = [282, 9, 0];
    let sender = t.actors[0].identity().roles[2];
    // This conserves the supply, but it is not the state authorized by the buyer.
    assert!(validate(
        &m.profile().unwrap(),
        sender,
        &substituted.args(&r).unwrap(),
        13
    )
    .is_err());
    let old_packet = open.args(&r).unwrap();
    assert!(validate(&open.profile().unwrap(), sender, &old_packet, 13).is_err());
    let mut changed = r;
    if let Action::Reserve(terms) = &mut changed.intent.action {
        terms.expected[0] ^= 1;
    }
    assert!(m.next(&changed, 13).is_err());
}

#[test]
fn refund_restores_earnings_and_binds_original_payee() {
    let t = Trial::new();
    let (m, id) = t.claimed();
    let paid = m
        .next(&t.sign(&m, 1, Action::Deliver(id, false)), 20)
        .unwrap();
    let mut terms = t.terms();
    terms.buyer = 1;
    terms.seller = 2;
    terms.service = 2;
    let job = terms.id(t.anchor.id());
    let reserved = paid
        .next(&t.sign(&paid, 1, Action::Reserve(terms.clone())), 21)
        .unwrap();
    assert_eq!(reserved.retained, [0; 3]);
    assert!(reserved
        .next(&t.sign(&reserved, 0, Action::Expire(id)), 100)
        .is_err());
    for actor in 0..3 {
        let r = t.sign(&reserved, actor, Action::Expire(job));
        let closed = reserved.next(&r, 100).unwrap();
        assert_eq!(closed.cash, [291, 9, 0]);
        assert_eq!(closed.retained, [0, 9, 0]);
        assert!(closed.next(&r, 101).is_err());
        // Refreshing a deadline cannot reset the consumed input.
        terms.deadline = 200;
        let retry = t.sign(&closed, 1, Action::Reserve(terms.clone()));
        assert!(closed.next(&retry, 102).is_err());
    }
}

#[test]
fn bounded_goals_respect_funds_and_offer_availability() {
    let t = Trial::new();
    let m = t.boot();
    let goal = Goal {
        service: 2,
        artifact: vec![1; 512],
        expected: [1; 32],
        size: 512,
        budget: 9,
        local_cost: 12,
    };
    assert!(choose(&m, 1, &goal, 1).unwrap().is_none());
    assert!(choose(&m, 0, &goal, 1).unwrap().is_some());
    let mut over = goal;
    over.artifact.push(0);
    assert!(choose(&m, 0, &over, 1).is_err());
    let mut terms = t.terms();
    terms.artifact = over.artifact;
    assert!(m.next(&t.sign(&m, 0, Action::Reserve(terms)), 1).is_err());
}
