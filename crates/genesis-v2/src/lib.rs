// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

#![forbid(unsafe_code)]
//! Genesis v0.2.0. Validation and reduction share no ambient settings, I/O or clock.
pub mod policy;
use anyhow::{anyhow, ensure, Result};
use ed25519_dalek::{PublicKey, Signature};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;

pub type Key = [u8; 32];
pub type Id = u8;
pub const DOMAIN: &str = "libra2.genesis.v0.2.0";
pub const SERVICE: &str = "sort.multiset.u64.v1";
pub const RULES: &str = include_str!("../charter.json");
pub fn digest<T: Serialize>(value: &T) -> Key {
    Sha256::digest(&bcs::to_bytes(value).expect("canonical protocol type")).into()
}
pub fn measurement() -> Key {
    digest(&(RULES, include_str!("lib.rs"), include_str!("policy.rs")))
}
pub fn verify(key: &Key, msg: &Key, sig: &[u8]) -> Result<()> {
    PublicKey::from_bytes(key)?.verify_strict(msg, &Signature::from_bytes(sig)?)?;
    Ok(())
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum Status {
    Active,
    Suspended,
    Revoked,
    Retired,
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Identity {
    pub roles: [Key; 3], // execution, service, governance
    pub generation: u64,
    pub until: u64,
    pub measurement: Key,
    pub status: Status,
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Charter {
    pub policy: Key,
    pub nonce: Key,
    pub issuer: Key,
    pub gate: Key,
    pub founders: [Identity; 3],
    pub seats: [Key; 7],
    pub lab: bool,
    pub max_orders: u64,
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, Default)]
pub struct Usage(pub [u64; 6]); // spend, work, instruction units, bytes, messages, admissions
impl Usage {
    fn charge(&mut self, delta: [u64; 6], limits: [u64; 6]) -> Result<()> {
        for ((n, inc), cap) in self.0.iter_mut().zip(delta).zip(limits) {
            *n = n
                .checked_add(inc)
                .ok_or_else(|| anyhow!("meter overflow"))?;
            ensure!(*n <= cap, "quota");
        }
        Ok(())
    }
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Account {
    pub identity: Identity,
    pub root: Id,
    pub parent: Option<Id>,
    pub cash: u64,
    pub retained: u64,
    pub wins: u64,
    pub buys: u64,
    pub child: bool,
    pub usage: Usage,
}
impl Account {
    fn new(identity: Identity, root: Id, parent: Option<Id>, cash: u64) -> Self {
        Self {
            identity,
            root,
            parent,
            cash,
            retained: 0,
            wins: 0,
            buys: 0,
            child: false,
            usage: Usage::default(),
        }
    }
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Job {
    pub id: Key,
    pub number: u64,
    pub buyer: Id,
    pub seller: Id,
    pub values: Vec<u64>,
    pub earned: u64,
    pub left: u8,
    pub claim: Option<Key>,
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct State {
    pub charter: Charter,
    pub rev: u64,
    pub tip: Key,
    pub accounts: Vec<Account>,
    pub pending: Option<Job>,
    pub orders: u64,
    pub cursor: Id,
    pub focus: bool,
    pub epochs: u64,
    pub stats: Vec<[[u64; 2]; 2]>,
    pub performance: [[u64; 2]; 3],
    pub families: [Usage; 3],
    pub network: Usage,
    pub previous: Vec<Key>,
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum Action {
    Open {
        seller: Id,
        price: u64,
        input: Vec<u64>,
        fuel: u64,
    },
    Claim {
        job: Key,
    },
    Deliver {
        job: Key,
        output: Vec<u64>,
        receipt: Vec<u8>,
    },
    Pulse {
        job: Key,
        witness: Id,
    },
    Elect {
        seats: [Id; 3],
        focus: [bool; 3],
    },
    Rotate(Identity),
    Spawn(Identity),
    Suspend,
    Revoke,
    Renew {
        until: u64,
    },
    Retire,
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Intent {
    pub domain: Key,
    pub pre: Key,
    pub sequence: u64,
    pub expires: u64,
    pub actor: Id,
    pub generation: u64,
    pub action: Action,
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Request {
    pub intent: Intent,
    pub signatures: Vec<Vec<u8>>,
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Profile {
    pub relay: Key,
    pub rev: u64,
    pub raw: Vec<u8>,
    pub cash: Vec<u64>,
    pub retained: Vec<u64>,
    pub escrow: u64,
}
impl Profile {
    pub fn new(relay: Key, s: &State) -> Result<Self> {
        Ok(Self {
            relay,
            rev: s.rev,
            raw: bcs::to_bytes(s)?,
            cash: s.accounts.iter().map(|a| a.cash).collect(),
            retained: s.accounts.iter().map(|a| a.retained).collect(),
            escrow: if s.pending.is_some() { 9 } else { 0 },
        })
    }
    pub fn args(&self, request: &Request) -> Result<Vec<Vec<u8>>> {
        Ok(vec![
            bcs::to_bytes(&self.rev)?,
            bcs::to_bytes(&bcs::to_bytes(request)?)?,
            bcs::to_bytes(&self.raw)?,
            bcs::to_bytes(&self.cash)?,
            bcs::to_bytes(&self.retained)?,
            bcs::to_bytes(&self.escrow)?,
        ])
    }
    pub fn validate(&self, sender: Key, args: &[Vec<u8>]) -> Result<()> {
        ensure!(
            sender == self.relay && args.len() == 6 && args[1].len() <= 4096,
            "route"
        );
        let before: State = bcs::from_bytes(&self.raw)?;
        ensure!(*self == Self::new(sender, &before)?, "pre-state");
        let request: Request = bcs::from_bytes(&bcs::from_bytes::<Vec<u8>>(&args[1])?)?;
        let post = before.apply(&request)?;
        ensure!(
            Self::new(sender, &post)?.args(&request)? == args,
            "post-state"
        );
        Ok(())
    }
}

impl State {
    pub fn genesis(charter: Charter, strict: bool) -> Result<Self> {
        // No approved hardware roots ship in this version.
        ensure!(charter.lab && !strict, "hardware evidence unavailable");
        ensure!(
            charter.policy == measurement()
                && charter.nonce != [0; 32]
                && matches!(charter.max_orders, 64 | 2000),
            "policy"
        );
        let mut seen = BTreeSet::new();
        for k in charter.seats.iter().chain([&charter.gate, &charter.issuer]) {
            ensure!(*k != [0; 32] && seen.insert(*k), "duplicate authority");
        }
        let mut accounts = vec![];
        for (i, id) in charter.founders.iter().enumerate() {
            ensure!(
                id.status == Status::Active
                    && id.generation == 0
                    && id.measurement == charter.policy
                    && (1..=8192).contains(&id.until),
                "evidence"
            );
            for k in id.roles {
                PublicKey::from_bytes(&k)?;
                ensure!(seen.insert(k), "duplicate role");
            }
            accounts.push(Account::new(
                id.clone(),
                i as Id,
                None,
                if i == 0 { 300 } else { 0 },
            ));
        }
        Ok(Self {
            tip: digest(&(DOMAIN, &charter)),
            charter,
            rev: 0,
            accounts,
            pending: None,
            orders: 0,
            cursor: 0,
            focus: false,
            epochs: 0,
            stats: vec![[[0; 2]; 2]; 3],
            performance: [[0; 2]; 3],
            families: Default::default(),
            network: Usage::default(),
            previous: vec![],
        })
    }
    pub fn acct(&self, i: Id) -> Result<&Account> {
        self.accounts
            .get(i as usize)
            .ok_or_else(|| anyhow!("unadmitted"))
    }
    fn role(&self, i: Id, role: usize) -> Result<Key> {
        let a = &self.acct(i)?.identity;
        ensure!(
            a.status == Status::Active
                && a.until > self.rev
                && a.measurement == self.charter.policy,
            "inactive"
        );
        Ok(a.roles[role])
    }
    pub fn intent(&self, actor: Id, action: Action) -> Result<Intent> {
        Ok(Intent {
            domain: digest(&(DOMAIN, &self.charter)),
            pre: digest(self),
            sequence: self.rev + 1,
            expires: self.rev + 1,
            actor,
            generation: self.acct(actor)?.identity.generation,
            action,
        })
    }
    pub fn ballot(&self) -> ([Id; 3], [bool; 3]) {
        let seats = std::array::from_fn(|r| {
            let family: Vec<_> = self
                .accounts
                .iter()
                .enumerate()
                .filter(|(_, a)| a.root as usize == r)
                .collect();
            family[self.epochs as usize % family.len()].0 as Id
        });
        (seats, self.performance.map(|[ok, n]| ok * 10 < n * 9))
    }
    pub fn purchase(&self) -> Result<(Id, Action)> {
        ensure!(
            self.pending.is_none()
                && self.orders < self.charter.max_orders
                && self.orders < (self.epochs + 1) * 30,
            "boundary"
        );
        let n = self.accounts.len();
        let buyer = (0..n)
            .map(|j| (j + self.cursor as usize) % n)
            .find(|&j| self.accounts[j].cash >= 9)
            .ok_or_else(|| anyhow!("no buyer"))?;
        let (seller, input, fuel) = policy::choose(
            self.orders,
            buyer,
            self.accounts[buyer].cash,
            self.focus,
            &self.stats,
        )?;
        Ok((
            buyer as Id,
            Action::Open {
                seller: seller as Id,
                price: 9,
                input,
                fuel,
            },
        ))
    }
    pub fn job(&self, id: Key) -> Result<&Job> {
        self.pending
            .as_ref()
            .filter(|p| p.id == id && p.left > 0)
            .ok_or_else(|| anyhow!("no reservation"))
    }
    pub fn right(&self, id: Key) -> Result<Key> {
        let p = self.job(id)?;
        self.role(p.buyer, 0)?;
        self.role(p.seller, 1)?;
        ensure!(p.claim.is_some(), "unclaimed");
        Ok(digest(&(
            DOMAIN,
            SERVICE,
            self.charter.gate,
            digest(self),
            p,
            9u64,
            self.acct(p.seller)?.identity.generation,
        )))
    }
    pub fn keys(&self, intent: &Intent) -> Result<Vec<Key>> {
        let i = intent.actor;
        ensure!(
            *intent == self.intent(i, intent.action.clone())?,
            "stale or foreign intent"
        );
        Ok(match &intent.action {
            Action::Claim { .. } | Action::Deliver { .. } => vec![self.role(i, 1)?],
            Action::Pulse { witness, .. } => {
                ensure!(
                    self.acct(*witness)?.root != self.acct(i)?.root,
                    "duplicate lineage"
                );
                vec![self.role(i, 0)?, self.role(*witness, 0)?]
            },
            Action::Elect { seats, .. } => seats
                .iter()
                .map(|&a| self.role(a, 2))
                .collect::<Result<_>>()?,
            Action::Rotate(new) | Action::Spawn(new) => {
                let mut keys = vec![self.role(i, 0)?, self.charter.issuer];
                keys.extend(new.roles);
                keys
            },
            Action::Suspend | Action::Revoke => vec![self.charter.issuer],
            Action::Renew { .. } => vec![self.acct(i)?.identity.roles[0], self.charter.issuer],
            _ => vec![self.role(i, 0)?],
        })
    }
    pub fn apply(&self, r: &Request) -> Result<Self> {
        ensure!(
            self.charter.policy == measurement()
                && self.rev < 8192
                && bcs::to_bytes(r)?.len() <= 4090,
            "bounds"
        );
        let keys = self.keys(&r.intent)?;
        ensure!(keys.len() == r.signatures.len(), "proof count");
        let msg = digest(&r.intent);
        for (key, sig) in keys.iter().zip(&r.signatures) {
            verify(key, &msg, sig)?;
        }
        let mut s = self.clone();
        s.rev += 1;
        s.tip = digest(&(self.tip, msg));
        let i = r.intent.actor;
        let idx = i as usize;
        let a = self.acct(i)?;
        let family = a.root as usize;
        let mut cost = [
            0,
            0,
            0,
            bcs::to_bytes(r)?.len() as u64,
            keys.len() as u64,
            0,
        ];
        match &r.intent.action {
            Action::Open {
                seller,
                input,
                fuel,
                ..
            } => {
                ensure!(
                    self.purchase()? == (i, r.intent.action.clone()),
                    "unauthorized purchase"
                );
                self.role(*seller, 1)?;
                let earned = a.retained.min(9);
                s.accounts[idx].cash -= 9;
                s.accounts[idx].retained -= earned;
                s.orders += 1;
                s.cursor = i + 1;
                s.pending = Some(Job {
                    id: msg,
                    number: s.orders,
                    buyer: i,
                    seller: *seller,
                    values: input.clone(),
                    earned,
                    left: 2,
                    claim: None,
                });
                cost[0] = 9;
                cost[2] = *fuel;
            },
            Action::Claim { job } => {
                let p = self.job(*job)?;
                self.role(p.buyer, 0)?;
                ensure!(p.seller == i && p.claim.is_none(), "wrong claim");
                s.pending.as_mut().unwrap().claim = Some(msg);
                cost[1] = 1;
                cost[2] = p.values.len() as u64 * 32;
            },
            Action::Deliver {
                job,
                output,
                receipt,
            } => {
                let p = self.job(*job)?;
                ensure!(p.seller == i, "wrong payee");
                verify(
                    &self.charter.gate,
                    &digest(&(self.right(*job)?, output)),
                    receipt,
                )?;
                let mut sorted = p.values.clone();
                sorted.sort_unstable();
                ensure!(sorted == *output, "wrong result");
                s.accounts[idx].cash += 9;
                s.accounts[idx].retained += 9;
                s.accounts[idx].wins += 1;
                s.accounts[p.buyer as usize].buys += 1;
                s.close(p, true);
            },
            Action::Pulse { job, .. } => {
                let p = self.job(*job)?;
                ensure!(i == p.buyer, "buyer");
                if p.left == 1 {
                    s.accounts[idx].cash += 9;
                    s.accounts[idx].retained += p.earned;
                    s.close(p, false);
                } else {
                    s.pending.as_mut().unwrap().left -= 1;
                }
            },
            Action::Elect { seats, focus } => {
                ensure!(
                    self.pending.is_none()
                        && self.orders == (self.epochs + 1) * 30
                        && i == seats[0]
                        && (*seats, *focus) == self.ballot(),
                    "ballot"
                );
                s.epochs += 1;
                s.focus = focus.iter().filter(|x| **x).count() >= 2;
                s.performance = [[0; 2]; 3];
            },
            Action::Rotate(new) | Action::Spawn(new) => {
                ensure!(
                    new.measurement == self.charter.policy
                        && new.status == Status::Active
                        && self.rev + 1 < new.until
                        && new.until <= 8192,
                    "appraisal"
                );
                let mut used: BTreeSet<_> = self
                    .accounts
                    .iter()
                    .flat_map(|a| a.identity.roles)
                    .collect();
                used.extend(self.previous.iter().copied());
                used.extend(self.charter.seats);
                used.extend([self.charter.issuer, self.charter.gate]);
                ensure!(new.roles.iter().all(|&k| used.insert(k)), "key reuse");
                if matches!(r.intent.action, Action::Rotate(_)) {
                    ensure!(
                        self.pending.as_ref().is_some_and(|p| p.buyer == i)
                            && a.buys >= 2
                            && a.identity.generation == 0
                            && new.generation == 1,
                        "handover"
                    );
                    s.previous.extend(a.identity.roles);
                    s.accounts[idx].identity = new.clone();
                } else {
                    ensure!(
                        self.pending.is_none()
                            && a.wins >= 3
                            && a.buys >= 1
                            && a.retained >= 21
                            && !a.child
                            && self.accounts.len() < 12
                            && new.generation == 0,
                        "reproduction"
                    );
                    s.accounts[idx].cash -= 12;
                    s.accounts[idx].retained -= 12;
                    s.accounts[idx].child = true;
                    s.accounts
                        .push(Account::new(new.clone(), a.root, Some(i), 12));
                    s.stats.push([[0; 2]; 2]);
                    cost[0] = 12;
                    cost[5] = 1;
                }
            },
            Action::Suspend | Action::Revoke | Action::Retire | Action::Renew { .. } => {
                ensure!(
                    matches!(a.identity.status, Status::Active | Status::Suspended),
                    "terminal"
                );
                let id = &mut s.accounts[idx].identity;
                id.status = match r.intent.action {
                    Action::Suspend => {
                        ensure!(id.status == Status::Active, "suspended");
                        Status::Suspended
                    },
                    Action::Revoke => Status::Revoked,
                    Action::Retire => {
                        ensure!(self.pending.is_none(), "obligation");
                        Status::Retired
                    },
                    Action::Renew { until } => {
                        ensure!(
                            until > id.until && until > s.rev && until <= 8192,
                            "renewal"
                        );
                        id.until = until;
                        Status::Active
                    },
                    _ => unreachable!(),
                };
            },
        }
        // Refund, revocation and settlement have a separate reserve bounded by rev and order caps.
        if !matches!(
            r.intent.action,
            Action::Pulse { .. } | Action::Deliver { .. } | Action::Revoke | Action::Suspend
        ) {
            s.accounts[idx]
                .usage
                .charge(cost, [1350, 150, 180000, 200000, 500, 1])?;
            s.families[family].charge(cost, [1800, 180, 220000, 300000, 700, 9])?;
            s.network
                .charge(cost, [2700, 270, 330000, 500000, 1000, 9])?;
        }
        ensure!(
            s.accounts
                .iter()
                .all(|a| a.retained <= a.cash && a.cash <= 300)
                && s.accounts.iter().map(|a| a.cash).sum::<u64>()
                    + if s.pending.is_some() { 9 } else { 0 }
                    == 300,
            "conservation"
        );
        Ok(s)
    }
    fn close(&mut self, p: &Job, paid: bool) {
        self.pending = None;
        let root = self.accounts[p.buyer as usize].root as usize;
        for n in [
            &mut self.stats[p.seller as usize][(p.values.len() > 16) as usize],
            &mut self.performance[root],
        ] {
            n[0] += paid as u64;
            n[1] += 1;
        }
    }
}

pub mod lab;
