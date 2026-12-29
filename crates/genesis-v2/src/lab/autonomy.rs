// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Closed three-principal software profile. All effects validated during VM execution.
use crate::{digest, verify, Charter, Key, Profile, Status};
use anyhow::{ensure, Context, Result};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;
pub const PREFIX: &[u8] = b"L2-MANIFEST-021";
pub const PRICE: u64 = 9;
pub const TTL: u64 = 12_000_000;
pub fn policy() -> Key {
    digest(&("Libra2/0.2.1/manifest/sha256", include_str!("autonomy.rs")))
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Anchor {
    pub chain: u8,
    pub genesis: Key,
    pub waypoint: String,
    pub charter: Key,
    pub unique: Key,
    pub policy: Key,
}
impl Anchor {
    pub fn id(&self) -> Key {
        digest(&("LIBRA2::GENESIS::0.2.1::DEPLOY", self))
    }

    pub fn check(&self, c: &Charter) -> Result<()> {
        ensure!(
            self.chain == 4
                && self.genesis != [0; 32]
                && self.waypoint.len() == 66
                && self.waypoint.starts_with("0:")
                && self.waypoint.as_bytes()[2..]
                    .iter()
                    .all(u8::is_ascii_hexdigit)
                && self.policy == policy()
                && self.unique == c.nonce
                && self.charter == digest(c),
            "deployment"
        );
        Ok(())
    }
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Terms {
    pub buyer: u8,
    pub seller: u8,
    pub service: u8,
    pub price: u64,
    pub artifact: Vec<u8>,
    pub expected: Key,
    pub size: u64,
    pub deadline: u64,
}
impl Terms {
    pub fn result(&self) -> bool {
        self.size == self.artifact.len() as u64
            && Key::from(Sha256::digest(&self.artifact)) == self.expected
    }

    pub fn id(&self, network: Key) -> Key {
        digest(&("LIBRA2::CAP::021", network, self))
    }
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum Phase {
    Reserved,
    Claimed,
    Paid(bool),
    Refunded,
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Ticket {
    pub terms: Terms,
    pub earned: u64,
    pub phase: Phase,
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum Action {
    Activate(Anchor),
    Reserve(Terms),
    Claim(Key),
    Deliver(Key, bool),
    Expire(Key),
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Intent {
    pub deployment: Key,
    pub previous: Key,
    pub revision: u64,
    pub actor: u8,
    pub generation: u64,
    pub role: u8,
    pub until: u64,
    pub action: Action,
}
impl Intent {
    pub fn input(&self) -> Vec<u8> {
        bcs::to_bytes(&("LIBRA2::GENESIS::0.2.1::INTENT", self)).unwrap()
    }

    pub fn message(&self) -> Key {
        Sha256::digest(&self.input()).into()
    }
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Signed {
    pub intent: Intent,
    pub signatures: Vec<Vec<u8>>,
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Market {
    pub charter: Charter,
    pub anchor: Option<Anchor>,
    pub rev: u64,
    pub cash: [u64; 3],
    pub retained: [u64; 3],
    pub orders: Vec<Ticket>,
    pub last: u8,
    pub sequence: [u64; 3],
}
pub fn provider(service: u8) -> Option<u8> {
    match service {
        1 => Some(1),
        2 => Some(2),
        _ => None,
    }
}
impl Market {
    pub fn genesis(c: Charter, strict: bool) -> Result<Self> {
        ensure!(!strict && c.lab, "no appraised hardware root");
        ensure!(
            c.policy == policy() && c.nonce != [0; 32] && c.max_orders == 8,
            "charter"
        );
        let mut keys = BTreeSet::new();
        for key in c
            .seats
            .into_iter()
            .chain(c.founders.iter().flat_map(|a| a.roles))
        {
            ensure!(key != [0; 32] && keys.insert(key), "duplicate key");
        }
        for a in &c.founders {
            ensure!(
                a.measurement == policy()
                    && a.status == Status::Active
                    && a.generation == 0
                    && a.until == 64,
                "admission"
            );
        }
        Ok(Self {
            charter: c,
            anchor: None,
            rev: 0,
            cash: [300, 0, 0],
            retained: [0; 3],
            orders: vec![],
            last: 0,
            sequence: [0; 3],
        })
    }

    pub fn network(&self) -> Result<Key> {
        Ok(self.anchor.as_ref().context("unactivated")?.id())
    }

    pub fn active(&self) -> Option<&Ticket> {
        self.orders
            .last()
            .filter(|x| matches!(x.phase, Phase::Reserved | Phase::Claimed))
    }

    pub fn profile(&self) -> Result<Profile> {
        let mut raw = PREFIX.to_vec();
        raw.extend(bcs::to_bytes(self)?);
        Ok(Profile {
            relay: self.charter.founders[0].roles[2],
            rev: self.rev,
            raw,
            cash: self.cash.to_vec(),
            retained: self.retained.to_vec(),
            escrow: if self.active().is_some() { PRICE } else { 0 },
        })
    }

    pub fn decode(p: &Profile) -> Result<Self> {
        let m: Self = bcs::from_bytes(p.raw.strip_prefix(PREFIX).context("legacy")?)?;
        ensure!(m.profile()? == *p, "accounting");
        Ok(m)
    }

    pub fn args(&self, r: &Signed) -> Result<Vec<Vec<u8>>> {
        let p = self.profile()?;
        Ok(vec![
            bcs::to_bytes(&p.rev)?,
            bcs::to_bytes(&bcs::to_bytes(r)?)?,
            bcs::to_bytes(&p.raw)?,
            bcs::to_bytes(&p.cash)?,
            bcs::to_bytes(&p.retained)?,
            bcs::to_bytes(&p.escrow)?,
        ])
    }

    pub fn intent(&self, actor: u8, action: Action) -> Result<Intent> {
        let a = self.charter.founders.get(actor as usize).context("actor")?;
        let (deployment, role, until) = match &action {
            Action::Activate(pin) => (pin.id(), 0, u64::MAX),
            Action::Reserve(t) => (self.network()?, 0, t.deadline),
            Action::Claim(_) | Action::Deliver(..) => (
                self.network()?,
                1,
                self.active().context("closed")?.terms.deadline,
            ),
            Action::Expire(_) => (self.network()?, 0, u64::MAX),
        };
        Ok(Intent {
            deployment,
            previous: digest(self),
            actor,
            generation: a.generation,
            revision: self.rev.checked_add(1).context("overflow")?,
            role,
            action,
            until,
        })
    }

    pub fn authenticate(&self, r: &Signed) -> Result<()> {
        let i = &r.intent;
        let expected = self.intent(i.actor, i.action.clone())?;
        ensure!(i.deployment == expected.deployment, "deployment");
        ensure!(*i == expected, "stale or wrong role");
        let ids = if matches!(i.action, Action::Activate(_)) {
            vec![0, 1, 2]
        } else {
            vec![i.actor]
        };
        ensure!(r.signatures.len() == ids.len(), "signers");
        for (sig, k) in r.signatures.iter().zip(ids) {
            let member = &self.charter.founders[k as usize];
            ensure!(
                member.status == Status::Active
                    && member.generation == i.generation
                    && member.until >= i.revision
                    && member.measurement == policy(),
                "identity"
            );
            verify(&member.roles[i.role as usize], &i.message(), sig)?;
        }
        Ok(())
    }

    pub fn next(&self, r: &Signed, now: u64) -> Result<Self> {
        self.authenticate(r)?;
        let i = &r.intent;
        let actor = i.actor as usize;
        let mut s = self.clone();
        s.rev = i.revision;
        s.last = i.actor;
        s.sequence[actor] = s.sequence[actor].checked_add(1).context("overflow")?;
        ensure!(now < i.until, "expired");
        match &i.action {
            Action::Activate(pin) => {
                ensure!(
                    self.rev == 0 && self.anchor.is_none() && actor == 0,
                    "activated"
                );
                pin.check(&self.charter)?;
                s.anchor = Some(pin.clone());
            },
            Action::Reserve(t) => {
                ensure!(
                    self.active().is_none()
                        && self.orders.len() < 8
                        && self
                            .orders
                            .iter()
                            .filter(|o| o.terms.buyer == i.actor)
                            .count()
                            < 3,
                    "quota"
                );
                ensure!(
                    t.buyer == i.actor
                        && t.seller != t.buyer
                        && provider(t.service) == Some(t.seller)
                        && t.price == PRICE
                        && (1..=512).contains(&t.artifact.len())
                        && (1..=512).contains(&t.size),
                    "terms"
                );
                ensure!(
                    t.deadline - now <= TTL
                        && !self
                            .orders
                            .iter()
                            .any(|o| o.terms.buyer == t.buyer && o.terms.artifact == t.artifact),
                    "reuse"
                );
                let earned = s.retained[actor].min(PRICE);
                s.cash[actor] = s.cash[actor].checked_sub(PRICE).context("funds")?;
                s.retained[actor] -= earned;
                s.orders.push(Ticket {
                    terms: t.clone(),
                    earned,
                    phase: Phase::Reserved,
                });
            },
            action => {
                let p = self.active().context("closed")?;
                let id = p.terms.id(self.network()?);
                let order = s.orders.last_mut().context("job")?;
                let seller = p.terms.seller as usize;
                let buyer = p.terms.buyer as usize;
                match action {
                    Action::Claim(k) => {
                        ensure!(
                            *k == id && seller == actor && p.phase == Phase::Reserved,
                            "claim"
                        );
                        order.phase = Phase::Claimed;
                    },
                    Action::Deliver(k, v) => {
                        ensure!(
                            *k == id
                                && seller == actor
                                && p.phase == Phase::Claimed
                                && *v == p.terms.result(),
                            "delivery"
                        );
                        order.phase = Phase::Paid(*v);
                        s.cash[seller] += PRICE;
                        s.retained[seller] += PRICE;
                    },
                    Action::Expire(k) => {
                        ensure!(*k == id && now >= p.terms.deadline, "early");
                        order.phase = Phase::Refunded;
                        s.cash[buyer] += PRICE;
                        s.retained[buyer] += p.earned;
                    },
                    _ => anyhow::bail!("unknown"),
                }
            },
        }
        ensure!(
            s.cash.iter().sum::<u64>() + s.profile()?.escrow == 300
                && (0..3).all(|a| s.retained[a] <= s.cash[a]),
            "conservation"
        );
        Ok(s)
    }
}
pub fn validate(p: &Profile, sender: Key, args: &[Vec<u8>], now: u64) -> Result<()> {
    ensure!(args.len() == 6 && args[1].len() <= 4096, "route");
    let s = Market::decode(p)?;
    let r: Signed = bcs::from_bytes(&bcs::from_bytes::<Vec<u8>>(&args[1])?)?;
    let m = s.next(&r, now)?;
    ensure!(
        m.charter.founders[m.last as usize].roles[2] == sender && m.args(&r)? == args,
        "substitution"
    );
    Ok(())
}
