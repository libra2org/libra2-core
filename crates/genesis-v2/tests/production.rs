// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

use ed25519_dalek::{Keypair, Signer};
use genesis_v2::lab::{keypair, production::*, Agents};
struct Rig {
    b: Book,
    k: Vec<Keypair>,
}
impl Rig {
    fn new() -> Self {
        let (_, mut c) = Agents::bootstrap(
            [0; 32],
            std::array::from_fn(|_| keypair().public.to_bytes()),
            32,
        );
        let k: Vec<_> = (0..7).map(|_| keypair()).collect();
        for i in 0..3 {
            for j in 0..2 {
                c.founders[i].roles[j] = k[2 * i + j].public.to_bytes();
            }
        }
        c.issuer = k[6].public.to_bytes();
        c.policy = policy();
        let mut rig = Self {
            b: Book::genesis(&c).unwrap(),
            k,
        };
        let dep = hex::encode(c.nonce);
        rig.b = rig.apply(0, Action::Activate(dep), &[0, 2, 4], 1).unwrap();
        rig
    }

    fn packet(&self, i: u8, action: Action, ids: &[usize]) -> Packet {
        let net = if let Action::Activate(d) = &action {
            d.clone()
        } else {
            self.b.deployment.clone()
        };
        let cmd = Command(
            net,
            self.b.rev + 1,
            i,
            self.b.members[i as usize].generation,
            i,
            1000,
            action,
        );
        let sigs = ids
            .iter()
            .map(|id| hex::encode(self.k[*id].sign(&hash("intent", &cmd).unwrap()).to_bytes()))
            .collect();
        Packet(cmd, sigs)
    }

    fn apply(&self, i: u8, a: Action, ids: &[usize], t: u64) -> anyhow::Result<Book> {
        self.b.next(&self.packet(i, a, ids), t)
    }
}
fn hold() -> Action {
    Action::Hold(Lot(0, 0, 1, vec![[0, 0, 6, 0, 5, 3, 1, 2, 2]]), 100)
}
#[test]
fn exclusive_hold_and_replay() {
    let mut r = Rig::new();
    let p = r.packet(0, hold(), &[0, 2]);
    assert!(r.apply(0, hold(), &[0], 2).is_err());
    assert!(r.apply(0, hold(), &[0, 0], 2).is_err());
    assert!(Rig::new().b.next(&p, 2).is_err());
    let next = r.b.next(&p, 2).unwrap();
    let mut args = next.args(&p).unwrap();
    let sender = unhex(&r.b.gas[0]).unwrap();
    validate(&r.b.profile().unwrap(), sender, &args, 2).unwrap();
    args[3][1] ^= 1;
    assert!(validate(&r.b.profile().unwrap(), sender, &args, 2).is_err());
    r.b = next;
    assert!(r.b.next(&p, 3).is_err());
    assert!(r.apply(0, hold(), &[0, 2], 3).is_err());
    assert!(r.apply(2, Action::Expire(100), &[4], 99).is_err());
    r.b = r.apply(2, Action::Expire(100), &[4], 100).unwrap();
    assert_eq!(r.b.cash, [300, 0, 0]);
    assert_eq!(r.b.inventory.cutter, 0);
    assert!(r.apply(2, Action::Expire(100), &[4], 101).is_err());
}
#[test]
fn consumed_rights_do_not_regenerate() {
    let mut r = Rig::new();
    r.b = r.apply(0, hold(), &[0, 2], 2).unwrap();
    assert!(r.apply(1, Action::Finish(0, 6), &[3], 3).is_err());
    r.b = r.apply(0, Action::Cut(100), &[1], 3).unwrap();
    assert!(r.apply(2, Action::Finish(0, 6), &[5], 4).is_err());
    assert!(r.apply(1, Action::Finish(0, 7), &[3], 4).is_err());
    r.b = r.apply(2, Action::Expire(100), &[4], 100).unwrap();
    assert_eq!(r.b.inventory.stock, [6, 0]);
    assert_eq!(r.b.cash, [300, 0, 0]);
    assert!(r
        .apply(0, Action::Rescue(0, 2, 1, 200), &[0, 4], 101)
        .is_err());
    r.b = r
        .apply(0, Action::Rescue(0, 2, 3, 200), &[0, 4], 101)
        .unwrap();
    r.b = r.apply(2, Action::Finish(0, 6), &[5], 102).unwrap();
    assert_eq!(r.b.cash, [298, 0, 2]);
    assert!(r.b.inventory.wip.is_empty());
    assert_eq!(r.b.inventory.products.len(), 1);
    assert!(r
        .apply(0, Action::Rescue(0, 1, 3, 300), &[0, 2], 103)
        .is_err());
}
#[test]
fn rotation_during_order_does_not_change_capacity() {
    let mut r = Rig::new();
    r.b = r.apply(0, hold(), &[0, 2], 2).unwrap();
    r.k.extend([keypair(), keypair()]);
    r.b = r
        .apply(
            1,
            Action::Rotate(
                hex::encode(r.k[7].public.to_bytes()),
                hex::encode(r.k[8].public.to_bytes()),
            ),
            &[2, 6, 7, 8],
            3,
        )
        .unwrap();
    r.b = r.apply(0, Action::Cut(100), &[1], 4).unwrap();
    assert!(r.apply(1, Action::Finish(0, 6), &[3], 5).is_err());
    r.b = r.apply(1, Action::Finish(0, 6), &[8], 5).unwrap();
    assert_eq!(r.b.members[1].calls, 2);
    assert!(r.apply(0, Action::Vote(1), &[0, 0, 0], 6).is_err());
    assert!(r.apply(0, Action::Delegate(1), &[0], 6).is_err());
    assert!(r.apply(0, Action::Vote(2), &[0, 7, 4], 6).is_err());
    assert!(r.apply(0, Action::Vote(1), &[0, 7, 4], 6).is_ok());
}
#[test]
fn precedence_and_capacity() {
    let r = Rig::new();
    for part in [
        [0, 0, 6, 0, 3, 1, 1, 2, 2],
        [1, 0, 5, 0, 3, 2, 2, 2, 2],
        [1, 0, 4, 0, 3, 2, 1, 2, 2],
        [1, 0, 4, 0, 3, 1, 1, 2, 2],
        [1, 0, 4, 0, 3, 2, 2, 1, 2],
    ] {
        let act = Action::Hold(Lot(0, 0, 1, vec![[0, 0, 6, 0, 3, 1, 1, 2, 2], part]), 100);
        assert!(r.apply(0, act, &[0, 2, 4], 2).is_err());
    }
    assert!(r
        .apply(0, Action::Survey(2, vec![0; 100]), &[0, 5], 2)
        .is_err());
}

#[test]
fn keep_room_for_expiry_even_at_revision_and_call_limits() {
    let mut r = Rig::new();
    r.b.rev = 510;
    assert!(r.apply(0, hold(), &[0, 2], 2).is_err());
    r.b.rev = 509;
    r.b.members[2].calls = 500;
    assert!(r.apply(0, hold(), &[0, 2], 2).is_err());
    r.b.members[2].calls = 499;
    r.b = r.apply(0, hold(), &[0, 2], 2).unwrap();
    assert!(r.apply(0, Action::Vote(1), &[0, 2, 4], 3).is_err());
    r.b = r.apply(0, Action::Cut(100), &[1], 3).unwrap();
    r.b = r.apply(2, Action::Expire(100), &[4], 100).unwrap();
    assert_eq!((r.b.rev, r.b.members[2].calls, r.b.escrow), (512, 500, 0));
    assert!(r.b.active.is_none());
    assert_eq!(r.b.inventory.stock, [6, 0]);
}

#[test]
fn either_team_can_win_the_last_slot_but_never_both() {
    let r = Rig::new();
    let p = r.packet(0, hold(), &[0, 2]);
    let alternate = Action::Hold(Lot(0, 0, 1, vec![[1, 0, 7, 0, 3, 2, 2, 2, 1]]), 100);
    let q = r.packet(0, alternate, &[0, 4]);
    let before = r.b.clone();
    let mut live = r;
    for (winner, loser) in [(&p, &q), (&q, &p)] {
        live.b = before.next(winner, 2).unwrap();
        assert!(live.b.next(loser, 2).is_err());
        live.b = live.apply(0, Action::Cut(100), &[1], 3).unwrap();
        let part = live.b.inventory.wip[0];
        let provider = part[6];
        let work = usize::from(provider) * 2 + 1;
        live.b = live
            .apply(provider, Action::Finish(part[0], part[2]), &[work], 4)
            .unwrap();
        assert!(live.b.active.is_none());
        assert_eq!(live.b.escrow, 0);
        assert_eq!(live.b.inventory.products.len(), 1);
        let old = &loser.0;
        let ids = if provider == 1 { [0, 4] } else { [0, 2] };
        assert!(live.apply(0, old.6.clone(), &ids, 5).is_err());
    }
}

#[test]
fn partial_delivery_preserves_paid_part_and_refunds_only_remaining_fee() {
    let mut r = Rig::new();
    let parts = vec![[0, 0, 6, 0, 3, 2, 2, 2, 2], [1, 0, 4, 0, 3, 1, 1, 2, 3]];
    let offer = Action::Hold(Lot(0, 0, 1, parts.clone()), 100);
    r.b.members[2].calls = 499;
    assert!(r.apply(0, offer.clone(), &[0, 2, 4], 2).is_err());
    r.b.members[2].calls = 498;
    r.b = r.apply(0, offer, &[0, 2, 4], 2).unwrap();
    r.b = r.apply(0, Action::Cut(100), &[1], 3).unwrap();
    r.b = r.apply(2, Action::Finish(0, 6), &[5], 4).unwrap();
    assert_eq!((r.b.escrow, r.b.cash[2]), (3, 2));
    r.b = r.apply(2, Action::Expire(100), &[4], 100).unwrap();
    assert_eq!(r.b.cash, [298, 0, 2]);
    assert_eq!(r.b.inventory.stock, [10, 0]);
    assert_eq!(r.b.inventory.products, [parts[0]]);
    assert_eq!(r.b.inventory.wip, [parts[1]]);
    assert_eq!(r.b.escrow, 0);
    assert!(r.apply(0, Action::Expire(100), &[0], 101).is_err());
}
