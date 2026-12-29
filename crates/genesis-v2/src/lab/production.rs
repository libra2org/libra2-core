// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Private strip.kit.v1. Closed integer-only JSON, fixed declaration order.
//! User arguments are untrusted. All economic changes are recomputed by the VM.
use crate::{digest, verify, Charter, Key, Profile};
use anyhow::{ensure, Context, Result};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
pub const PREFIX: &[u8] = b"L2-PRODUCTION-040";
pub const SERVICE: &str = "strip.kit.v1";
pub const TTL: u64 = 30_000_000;
pub fn policy() -> Key {
    digest(&("LIBRA2/production/040", include_str!("production.rs")))
}
pub fn encode<T: Serialize>(x: &T) -> Result<Vec<u8>> {
    Ok(serde_json::to_vec(x)?)
}
pub fn hash<T: Serialize>(tag: &str, x: &T) -> Result<Key> {
    let mut h = Sha256::new();
    h.update(b"LIBRA2/040/");
    h.update(tag);
    h.update([0]);
    h.update(encode(x)?);
    Ok(h.finalize().into())
}
pub fn unhex(k: &str) -> Result<Key> {
    hex::decode(k)?
        .try_into()
        .map_err(|_| anyhow::anyhow!("key width"))
}
fn sig(key: &str, h: &Key, s: &str) -> Result<()> {
    verify(&unhex(key)?, h, &hex::decode(s)?)
}
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Lot(pub u8, pub u8, pub u8, pub Vec<Part>);
// order id, owner, width, release, due, eligible mask, finisher, slot, fee
pub type Part = [u8; 9];
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Team {
    pub lot: Lot,
    pub deadline: u64,
    pub cut: bool,
    pub done: Vec<u8>,
    pub income: Vec<u64>,
}
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Inventory {
    pub stock: Vec<u8>,
    pub cutter: u64,
    pub finish: [u64; 2],
    pub wip: Vec<Part>,
    pub products: Vec<Part>,
}
impl Inventory {
    fn new(n: u8) -> Self {
        Self {
            stock: vec![0; n as usize],
            cutter: 0,
            finish: [0; 2],
            wip: vec![],
            products: vec![],
        }
    }

    fn reserve(&mut self, lot: &Lot) -> Result<()> {
        let Lot(sheet, x, t, parts) = lot;
        ensure!(
            (1..=3).contains(&parts.len()) && (1..=60).contains(t),
            "cut"
        );
        let used = self.stock.get(*sheet as usize).context("sheet")?;
        ensure!(used == x && self.cutter & (1 << t) == 0, "stale right");
        let mut edge = *x;
        let mut seen = vec![];
        for &[id, b, w, r, d, mask, f, h, fee] in parts {
            ensure!(
                id < 64
                    && b < 3
                    && w > 0
                    && w <= 10
                    && r <= *t
                    && *t < h
                    && h < d
                    && d <= 63
                    && (1..=3).contains(&mask)
                    && (1..=2).contains(&f)
                    && mask & (1 << (f - 1)) != 0
                    && (1..=5).contains(&fee),
                "terms"
            );
            ensure!(
                !seen.contains(&id)
                    && !self
                        .products
                        .iter()
                        .chain(self.wip.iter())
                        .any(|p| p[0] == id),
                "spent"
            );
            seen.push(id);
            edge += w;
            ensure!(edge <= 10, "overlap");
            let slots = &mut self.finish[f as usize - 1];
            ensure!(*slots & (1 << h) == 0, "capacity");
            *slots |= 1 << h;
        }
        self.cutter |= 1 << t;
        Ok(())
    }

    fn cut(&mut self, lot: &Lot) {
        for p in &lot.3 {
            self.stock[lot.0 as usize] += p[2];
            self.wip.push(*p);
        }
    }

    fn accept(&mut self, id: u8, f: u8, width: u8) -> Result<Part> {
        let j = self
            .wip
            .iter()
            .position(|p| p[0] == id && p[6] == f && p[2] == width)
            .context("inspection")?;
        let p = self.wip.remove(j);
        self.products.push(p);
        Ok(p)
    }
}
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum Action {
    Activate(String),
    // Independently check a complete 10x10 coordinate grid of slot capacities.
    Survey(u8, Vec<u8>),
    Hold(Lot, u64),
    Cut(u64),
    Finish(u8, u8),
    Rescue(u8, u8, u8, u64),
    Expire(u64),
    // One isolated simulated shift. All three principals expressly pool net
    // receipts back to equal stakes at close under a separate study charter.
    Shift(u16, u8, Vec<Lot>, String),
    Rotate(String, String),
    Status(u8, u64, String),
    Delegate(u8),
    Vote(u8),
}
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Command(
    pub String,
    pub u64,
    pub u8,
    pub u64,
    pub u8,
    pub u64,
    pub Action,
);
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Packet(pub Command, pub Vec<String>);
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Member {
    pub buy: String,
    pub work: String,
    pub generation: u64,
    pub root: u8,
    pub until: u64,
    pub status: String,
    pub spent: u64,
    pub sales: u64,
    pub buys: u64,
    pub calls: u64,
    pub child: bool,
}
fn member(buy: String, work: String, root: u8) -> Member {
    Member {
        buy,
        work,
        root,
        generation: 0,
        until: 512,
        status: "active".into(),
        spent: 0,
        sales: 0,
        buys: 0,
        calls: 0,
        child: false,
    }
}
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Book {
    pub charter: String,
    pub deployment: String,
    pub issuer: String,
    pub gas: [String; 3],
    pub members: Vec<Member>,
    pub rev: u64,
    pub sequence: [u64; 3],
    pub cash: Vec<u64>,
    pub retained: Vec<u64>,
    pub escrow: u64,
    pub inventory: Inventory,
    pub active: Option<Team>,
    pub surveyed: [bool; 2],
    pub shift: u16,
    pub gross: [u64; 3],
    pub old_keys: Vec<String>,
    pub delegates: [u8; 3],
    pub preference: u8,
}
impl Book {
    pub fn genesis(c: &Charter) -> Result<Self> {
        ensure!(
            c.policy == policy()
                && c.lab
                && c.max_orders == 32
                && c.issuer != [0; 32]
                && c.nonce != [0; 32],
            "charter"
        );
        let mut keys = std::collections::BTreeSet::new();
        for key in c
            .seats
            .into_iter()
            .chain(c.founders.iter().flat_map(|f| f.roles))
            .chain([c.issuer])
        {
            ensure!(key != [0; 32] && keys.insert(key), "aliased key");
        }
        Ok(Self {
            charter: hex::encode(digest(c)),
            deployment: String::new(),
            issuer: hex::encode(c.issuer),
            gas: c.founders.each_ref().map(|f| hex::encode(f.roles[2])),
            members: c
                .founders
                .iter()
                .enumerate()
                .map(|(i, f)| member(hex::encode(f.roles[0]), hex::encode(f.roles[1]), i as u8))
                .collect(),
            rev: 0,
            sequence: [0; 3],
            cash: vec![300, 0, 0],
            retained: vec![0; 3],
            escrow: 0,
            inventory: Inventory::new(2),
            active: None,
            surveyed: [false; 2],
            shift: 0,
            gross: [0; 3],
            old_keys: vec![],
            delegates: [0, 1, 2],
            preference: 0,
        })
    }

    pub fn profile(&self) -> Result<Profile> {
        let mut raw = PREFIX.to_vec();
        raw.extend(encode(self)?);
        ensure!(raw.len() <= 16384, "book limit");
        Ok(Profile {
            relay: unhex(&self.gas[0])?,
            rev: self.rev,
            raw,
            cash: self.cash.clone(),
            retained: self.retained.clone(),
            escrow: self.escrow,
        })
    }

    pub fn decode(p: &Profile) -> Result<Self> {
        let b: Self = serde_json::from_slice(p.raw.strip_prefix(PREFIX).context("profile")?)?;
        ensure!(b.profile()? == *p, "profile binding");
        Ok(b)
    }

    pub fn args(&self, r: &Packet) -> Result<Vec<Vec<u8>>> {
        let p = self.profile()?;
        Ok(vec![
            bcs::to_bytes(&p.rev)?,
            bcs::to_bytes(&encode(r)?)?,
            bcs::to_bytes(&p.raw)?,
            bcs::to_bytes(&p.cash)?,
            bcs::to_bytes(&p.retained)?,
            bcs::to_bytes(&p.escrow)?,
        ])
    }

    fn lock(&mut self, i: usize, value: u64) -> Result<u64> {
        ensure!(self.cash[i] >= value, "budget");
        let retained = value.min(self.retained[i]);
        self.cash[i] -= value;
        self.retained[i] -= retained;
        self.escrow += value;
        Ok(retained)
    }

    fn pay(&mut self, i: usize, value: u64) -> Result<()> {
        self.escrow = self.escrow.checked_sub(value).context("escrow")?;
        self.cash[i] += value;
        self.retained[i] += value;
        Ok(())
    }

    pub fn next(&self, p: &Packet, now: u64) -> Result<Self> {
        let Packet(cmd, proofs) = p;
        let Command(network, rev, a, g, payer, until, action) = cmd;
        let i = *a as usize;
        let m = self.members.get(i).context("principal")?;
        ensure!(
            *rev == self.rev + 1
                && *rev <= 512
                && *g == m.generation
                && *payer < 3
                && *until > now
                && *until - now <= TTL,
            "context"
        );
        let live = |x: &Member| x.status == "active" && x.until >= *rev;
        let mut s = self.clone();
        s.rev = *rev;
        s.sequence[*payer as usize] += 1;
        let admin = matches!(action, Action::Status(..));
        if self.rev == 0 {
            ensure!(matches!(action, Action::Activate(_)), "inactive");
        } else {
            ensure!(network == &self.deployment, "deployment");
        }
        ensure!(admin || live(m), "credential");
        let mut keys = vec![
            if admin {
                self.issuer.as_str()
            } else if matches!(action, Action::Finish(..) | Action::Cut(..)) {
                &m.work
            } else {
                &m.buy
            },
        ];
        let operation = hash("intent", cmd)?;
        match action {
            Action::Activate(id) => {
                ensure!(
                    self.rev == 0 && i == 0 && network == id && unhex(id)? != [0; 32],
                    "activation"
                );
                keys = self.members.iter().map(|x| x.buy.as_str()).collect();
                s.deployment = id.clone();
            },
            Action::Survey(worker, grid) => {
                ensure!(
                    i == 0 && (1..=2).contains(worker) && self.active.is_none() && self.rev <= 3,
                    "survey"
                );
                let j = *worker as usize;
                ensure!(
                    live(&self.members[j])
                        && !self.surveyed[j - 1]
                        && grid.len() == 100
                        && self.cash[0] >= 100,
                    "worker"
                );
                for (k, v) in grid.iter().enumerate() {
                    let (w, n) = (k % 10 + 1, k / 10 + 1);
                    let per = 10 / w;
                    let answer = if j == 1 {
                        n.div_ceil(per)
                    } else {
                        n.div_ceil(per) * 10 - n * w
                    };
                    ensure!(*v as usize == answer, "incorrect survey");
                }
                keys.push(&self.members[j].work);
                s.surveyed[j - 1] = true;
                s.cash[0] -= 100;
                s.cash[j] += 100;
                s.retained[j] += 100;
            },
            Action::Hold(lot, deadline) => {
                ensure!(
                    self.active.is_none()
                        && self.shift == 0
                        && i == 0
                        && *deadline > now
                        && *deadline - now <= TTL,
                    "hold"
                );
                s.inventory.reserve(lot)?;
                let mut team = Team {
                    lot: lot.clone(),
                    deadline: *deadline,
                    cut: false,
                    done: vec![],
                    income: vec![],
                };
                let mut required = [true, false, false];
                for p in &lot.3 {
                    let b = p[1] as usize;
                    required[b] = true;
                    required[p[6] as usize] = true;
                    team.income.push(s.lock(b, 1 + p[8] as u64)?);
                }
                keys.clear();
                for (j, needed) in required.into_iter().enumerate() {
                    if needed {
                        ensure!(live(&self.members[j]), "stale");
                        keys.push(&self.members[j].buy);
                    }
                }
                s.active = Some(team);
            },
            Action::Cut(deadline) => {
                let t = self.active.as_ref().context("idle")?;
                ensure!(
                    i == 0 && now < *deadline && *deadline == t.deadline && !t.cut,
                    "cut"
                );
                s.inventory.cut(&t.lot);
                let team = s.active.as_mut().unwrap();
                team.cut = true;
                for v in &mut team.income {
                    *v = v.saturating_sub(1);
                }
                s.pay(0, t.lot.3.len() as u64)?;
            },
            Action::Finish(id, width) => {
                let t = self.active.as_ref().context("idle")?;
                ensure!(
                    t.cut && now < t.deadline && t.lot.3.iter().any(|p| p[0] == *id),
                    "not committed"
                );
                let p = s.inventory.accept(*id, *a, *width)?;
                s.pay(i, p[8] as u64)?;
                let team = s.active.as_mut().unwrap();
                team.done.push(*id);
                if team.done.len() == team.lot.3.len() {
                    s.active = None;
                }
            },
            Action::Expire(deadline) => {
                let t = self.active.as_ref().context("closed")?;
                ensure!(t.deadline == *deadline && now >= *deadline, "expiry");
                if !t.cut {
                    s.inventory.cutter &= !(1 << t.lot.2);
                }
                for (index, p) in t.lot.3.iter().enumerate() {
                    if !t.done.contains(&p[0]) {
                        s.inventory.finish[p[6] as usize - 1] &= !(1 << p[7]);
                        let price = p[8] as u64 + u64::from(!t.cut);
                        s.escrow -= price;
                        s.cash[p[1] as usize] += price;
                        s.retained[p[1] as usize] += t.income[index];
                    }
                }
                s.active = None;
            },
            Action::Rescue(id, f, h, deadline) => {
                ensure!(
                    self.active.is_none()
                        && *deadline > now
                        && *deadline - now <= TTL
                        && (1..=2).contains(f),
                    "rescue"
                );
                let p = s
                    .inventory
                    .wip
                    .iter_mut()
                    .find(|p| p[0] == *id)
                    .context("missing part")?;
                ensure!(
                    p[1] == *a
                        && p[5] & (1 << (f - 1)) != 0
                        && *h >= p[7]
                        && *h < p[4]
                        && live(&self.members[*f as usize]),
                    "substitution"
                );
                let slots = &mut s.inventory.finish[*f as usize - 1];
                ensure!(*slots & (1 << h) == 0, "busy");
                *slots |= 1 << h;
                p[6] = *f;
                p[7] = *h;
                let part = *p;
                if *a != *f {
                    keys.push(&self.members[*f as usize].buy);
                }
                let income = s.lock(i, part[8] as u64)?;
                s.active = Some(Team {
                    lot: Lot(255, 0, 0, vec![part]),
                    deadline: *deadline,
                    cut: true,
                    done: vec![],
                    income: vec![income],
                });
            },
            Action::Shift(n, count, lots, seal) => {
                ensure!(
                    self.active.is_none()
                        && i == 0
                        && self.surveyed == [true, true]
                        && self.cash == [100, 100, 100]
                        && (self.shift > 0 || self.inventory.cutter == 0)
                        && *n == self.shift + 1
                        && (1..=32).contains(count)
                        && lots.len() <= 32
                        && unhex(seal)? != [0; 32],
                    "shift"
                );
                keys.clear();
                for member in &self.members {
                    ensure!(live(member), "inactive");
                    keys.extend([member.buy.as_str(), member.work.as_str()]);
                }
                s.shift = *n;
                s.inventory = Inventory::new(*count);
                s.gross = [0; 3];
                for lot in lots {
                    s.inventory.reserve(lot)?;
                    for p in &lot.3 {
                        s.lock(p[1] as usize, 1 + p[8] as u64)?;
                    }
                    s.inventory.cut(lot);
                    for p in &lot.3 {
                        s.inventory.accept(p[0], p[6], p[2])?;
                        s.pay(0, 1)?;
                        s.pay(p[6] as usize, p[8] as u64)?;
                        s.gross[0] += 1;
                        s.gross[p[6] as usize] += p[8] as u64;
                    }
                }
                // Redistribution by unanimous agreement cannot mint retained earnings.
                for j in 0..3 {
                    s.retained[j] = s.retained[j].min(100);
                }
                s.cash = vec![100; 3];
            },
            Action::Status(target, expiry, state) => {
                ensure!(
                    *target == *a && m.status != "retired" && m.status != "revoked",
                    "terminal identity"
                );
                ensure!(
                    matches!(
                        state.as_str(),
                        "suspended" | "retired" | "revoked" | "active"
                    ) && *expiry <= 512
                        && *expiry >= *rev,
                    "admission"
                );
                if state == "active" {
                    keys.push(&m.buy);
                }
                s.members[i].until = *expiry;
                s.members[i].status = state.clone();
            },
            Action::Rotate(b, w) => {
                for k in [b, w] {
                    ensure!(
                        unhex(k)? != [0; 32]
                            && hex::encode(unhex(k)?) == *k
                            && k != &self.issuer
                            && !self.gas.contains(k)
                            && !self.old_keys.contains(k)
                            && !self.members.iter().any(|x| &x.buy == k || &x.work == k),
                        "alias"
                    );
                }
                ensure!(b != w && self.old_keys.len() < 24, "key cap");
                keys.extend([self.issuer.as_str(), b.as_str(), w.as_str()]);
                s.old_keys.extend([m.buy.clone(), m.work.clone()]);
                s.members[i].buy = b.clone();
                s.members[i].work = w.clone();
                s.members[i].generation += 1;
            },
            Action::Delegate(j) => {
                let n = self.members.get(*j as usize).context("delegate")?;
                ensure!(live(n) && n.root == m.root && m.root == *a, "seat");
                s.delegates[m.root as usize] = *j;
            },
            Action::Vote(choice) => {
                ensure!(*choice < 2 && self.delegates[0] == *a, "preference");
                keys.clear();
                for (root, j) in self.delegates.iter().enumerate() {
                    let n = &self.members[*j as usize];
                    ensure!(live(n) && n.root as usize == root, "vote");
                    keys.push(&n.buy);
                }
                s.preference = *choice;
            },
        }
        ensure!(keys.len() == proofs.len(), "endorsement count");
        for (k, signature) in keys.iter().zip(proofs) {
            sig(k, &operation, signature)?;
        }
        s.members[i].calls += 1;
        ensure!(
            s.members[i].calls <= 500
                && s.members
                    .iter()
                    .filter(|x| x.root == m.root)
                    .map(|x| x.calls)
                    .sum::<u64>()
                    <= 700,
            "quota"
        );
        // Never spend the last possible close on an intermediate transition.
        // A keeper can expire the hold in one call at any unfinished boundary.
        if let Some(team) = &s.active {
            let pending = team.lot.3.len() - team.done.len() + usize::from(!team.cut);
            let last = s.rev + pending as u64;
            ensure!(last <= 512, "settlement horizon");
            let (seat, keeper) = s
                .members
                .iter()
                .enumerate()
                .rev()
                .find(|(_, k)| k.status == "active" && k.until >= last)
                .context("no keeper through settlement")?;
            let duties = team
                .lot
                .3
                .iter()
                .filter(|p| p[6] as usize == seat && !team.done.contains(&p[0]))
                .count()
                + usize::from(!team.cut && seat == 0);
            ensure!(keeper.calls + (duties as u64) < 500, "keeper reserve");
        }
        ensure!(
            s.inventory.stock.iter().map(|v| *v as usize).sum::<usize>()
                == s.inventory
                    .products
                    .iter()
                    .chain(s.inventory.wip.iter())
                    .map(|p| p[2] as usize)
                    .sum::<usize>()
                && (s.active.is_some() == (s.escrow > 0))
                && s.cash.iter().sum::<u64>() + s.escrow == 300
                && s.cash.iter().zip(&s.retained).all(|(x, y)| y <= x),
            "supply"
        );
        Ok(s)
    }
}
pub fn validate(p: &Profile, sender: Key, args: &[Vec<u8>], now: u64) -> Result<()> {
    ensure!(args.len() == 6 && args[1].len() < 4094, "payload");
    let request: Packet = serde_json::from_slice(&bcs::from_bytes::<Vec<u8>>(&args[1])?)?;
    let before = Book::decode(p)?;
    let after = before.next(&request, now)?;
    ensure!(
        unhex(&before.gas[request.0 .4 as usize])? == sender && after.args(&request)? == args,
        "transition"
    );
    Ok(())
}
