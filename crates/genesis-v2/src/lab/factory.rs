// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Private sheet.layout.v1. Closed integer-only JSON, fixed declaration order.
//! User arguments are untrusted. All economic changes are recomputed by the VM.
use crate::{digest, verify, Charter, Key, Profile};
use anyhow::{ensure, Context, Result};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
pub const PREFIX: &[u8] = b"L2-FACTORY-030";
pub const SERVICE: &str = "sheet.layout.v1";
pub const TTL: u64 = 30_000_000;
pub fn policy() -> Key {
    digest(&("LIBRA2/factory/030", include_str!("factory.rs")))
}
pub fn encode<T: Serialize>(x: &T) -> Result<Vec<u8>> {
    Ok(serde_json::to_vec(x)?)
}
pub fn hash<T: Serialize>(tag: &str, x: &T) -> Result<Key> {
    let mut h = Sha256::new();
    h.update(b"LIBRA2/030/");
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
pub struct Task(pub u16, pub u16, pub Vec<[u16; 5]>);
pub type Plan = Vec<[u16; 5]>;
impl Task {
    pub fn sheets(&self, plan: &Plan) -> Result<u16> {
        let Task(w, h, parts) = self;
        ensure!(
            (1..=256).contains(w)
                && (1..=256).contains(h)
                && (1..=48).contains(&parts.len())
                && parts.len() == plan.len(),
            "bounds"
        );
        let mut boxes = vec![];
        let mut used = 0u64;
        for (i, ([id, pw, ph, margin, rot], [pid, s, x, y, r])) in
            parts.iter().copied().zip(plan.iter().copied()).enumerate()
        {
            ensure!(
                usize::from(id) == i
                    && pid == id
                    && pw > 0
                    && ph > 0
                    && r <= rot
                    && rot <= 1
                    && margin <= 16
                    && usize::from(s) < parts.len(),
                "membership"
            );
            let (a, b) = if r == 0 { (pw, ph) } else { (ph, pw) };
            let right = x
                .checked_add(a)
                .and_then(|n| n.checked_add(margin * 2))
                .context("width")?;
            let top = y
                .checked_add(b)
                .and_then(|n| n.checked_add(margin * 2))
                .context("height")?;
            ensure!(right <= *w && top <= *h, "outside");
            for &(j, l, d, u, v) in &boxes {
                ensure!(
                    s != j || right <= l || x >= u || top <= d || y >= v,
                    "overlap"
                );
            }
            used |= 1u64 << s;
            boxes.push((s, x, y, right, top));
        }
        ensure!(used & (used + 1) == 0, "sheet gap");
        Ok(used.count_ones() as u16)
    }
}
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Quote(
    pub String,
    pub String,
    pub String,
    pub u8,
    pub u8,
    pub u64,
    pub String,
    pub u16,
    pub u16,
    pub u64,
    pub u64,
    pub u8,
);
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum Action {
    Activate(String),
    Open(Quote, String, Task, Plan),
    Deliver(String, Task, Plan),
    Expire(String),
    Rotate(String, String),
    Status(u8, u64, String),
    Child(String, String),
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
    pub income: u64,
    pub active: Option<Quote>,
    pub paid: Vec<String>,
    pub consumed: Vec<String>,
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
            income: 0,
            active: None,
            paid: vec![],
            consumed: vec![],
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
            } else if matches!(action, Action::Deliver(..)) {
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
            Action::Open(q, signature, t, base) => {
                let Quote(
                    dep,
                    name,
                    rid,
                    b,
                    seller,
                    generation,
                    task,
                    start,
                    target,
                    price,
                    end,
                    round,
                ) = q;
                let provider = self.members.get(*seller as usize).context("seller")?;
                ensure!(
                    self.active.is_none()
                        && live(provider)
                        && provider.generation == *generation
                        && provider.root != m.root
                        && *b == *a,
                    "mandate"
                );
                ensure!(
                    dep == network
                        && name == SERVICE
                        && *round <= 2
                        && end == until
                        && unhex(rid)? != [0; 32]
                        && !self.consumed.contains(rid)
                        && self.consumed.len() < 32,
                    "terms"
                );
                ensure!(
                    *task == hex::encode(hash("task", t)?)
                        && !self.paid.contains(task)
                        && *start == t.sheets(base)?
                        && *target > 0
                        && *target < *start,
                    "goal"
                );
                ensure!(
                    (1..=12).contains(price)
                        && *price <= u64::from(start - target) * 8
                        && m.spent + price <= 1350
                        && provider.sales < 150,
                    "budget"
                );
                let family: u64 = self
                    .members
                    .iter()
                    .filter(|x| x.root == m.root)
                    .map(|x| x.spent)
                    .sum();
                ensure!(family + price <= 1800, "lineage");
                sig(&provider.work, &hash("quote", q)?, signature)?;
                s.cash[i] = self.cash[i].checked_sub(*price).context("funds")?;
                s.income = self.retained[i].min(*price);
                s.retained[i] -= s.income;
                s.escrow = *price;
                s.members[i].spent += *price;
                s.members[i].buys += 1;
                s.consumed.push(rid.clone());
                s.active = Some(q.clone());
            },
            Action::Deliver(id, t, plan) => {
                let q = self.active.as_ref().context("closed")?;
                ensure!(
                    q.4 == *a
                        && *id == hex::encode(hash("quote", q)?)
                        && now < q.10
                        && *until == q.10
                        && q.6 == hex::encode(hash("task", t)?)
                        && t.sheets(plan)? <= q.8,
                    "delivery"
                );
                s.cash[i] += s.escrow;
                s.retained[i] += s.escrow;
                s.members[i].sales += 1;
                s.paid.push(q.6.clone());
                s.active = None;
                s.escrow = 0;
                s.income = 0;
            },
            Action::Expire(id) => {
                let q = self.active.as_ref().context("closed")?;
                ensure!(
                    now >= q.10 && *id == hex::encode(hash("quote", q)?),
                    "expiry"
                );
                let owner = q.3 as usize;
                s.cash[owner] += s.escrow;
                s.retained[owner] += s.income;
                s.active = None;
                s.escrow = 0;
                s.income = 0;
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
            Action::Rotate(b, w) | Action::Child(b, w) => {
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
                if matches!(action, Action::Rotate(..)) {
                    s.old_keys.extend([m.buy.clone(), m.work.clone()]);
                    s.members[i].buy = b.clone();
                    s.members[i].work = w.clone();
                    s.members[i].generation += 1;
                } else {
                    ensure!(
                        !m.child
                            && m.sales >= 3
                            && m.buys >= 1
                            && self.retained[i] >= 12
                            && self.cash[i] >= 21
                            && self.members.len() < 12,
                        "birth"
                    );
                    s.members[i].child = true;
                    s.members.push(member(b.clone(), w.clone(), m.root));
                    s.cash[i] -= 12;
                    s.cash.push(12);
                    s.retained[i] -= 12;
                    s.retained.push(0);
                }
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
        ensure!(
            s.cash.iter().sum::<u64>() + s.escrow == 300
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
