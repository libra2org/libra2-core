// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Opt-in 080. Only admitted keys can authorize a bounded resource transition.
//! Every authorization binds to a single finalized revision. Economic rights
//! cannot be detached from their beneficiary, stock, term or escrow.
use super::production::{encode, unhex};
use crate::{digest, verify, Charter, Key, Profile};
use anyhow::{bail, ensure, Context, Result};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

pub const PREFIX: &[u8] = b"L2-ENTERPRISE-080";
pub fn policy() -> Key {
    digest(&(
        "LIBRA2/enterprise/080",
        include_str!("enterprise.rs"),
        include_str!("enterprise.json"),
    ))
}
pub fn hash<T: Serialize>(tag: &str, v: &T) -> Result<Key> {
    let mut h = Sha256::new();
    h.update(b"LIBRA2/080/");
    h.update(tag);
    h.update([0]);
    h.update(encode(v)?);
    Ok(h.finalize().into())
}

// Order, gross customer price, provider compensation and current provider.
pub type Terms = [u16; 4];
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Job {
    pub terms: Terms,
    pub phase: String,
    pub receipt: String,
    pub opened: u64,
    pub permit: u64,
    pub transferred: bool,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Command(
    pub String,
    pub u64,
    pub [u64; 7],
    pub u64,
    pub String,
    pub Vec<Terms>,
    pub String,
    pub String,
);
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Packet(pub Command, pub Vec<String>, pub u8);
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Book {
    pub charter: String,
    pub deployment: String,
    pub gas: [String; 3],
    pub keys: Vec<String>,
    pub admission: String,

    pub generation: [u64; 7],
    pub committee: [String; 7],
    pub rev: u64,
    pub sequence: [u64; 3],
    pub cash: Vec<u64>,
    pub retained: Vec<u64>,
    pub escrow: u64,
    pub phase: String,
    pub jobs: Vec<Job>,
    pub expiry: u64,
    pub spend: Vec<[u64; 2]>,
    pub paid: u64,
    pub revenue: u64,
    pub distribution: Vec<u64>,
}
fn canonical(k: &str) -> Result<()> {
    let key = unhex(k)?;
    ensure!(key != [0; 32] && hex::encode(key) == k, "invalid key");
    Ok(())
}
impl Book {
    pub fn genesis(c: &Charter) -> Result<Self> {
        ensure!(c.policy == policy(), "policy");
        Self::audit_origin(c)
    }

    pub fn audit_origin(c: &Charter) -> Result<Self> {
        ensure!(c.lab && c.max_orders == 32 && c.nonce != [0; 32], "charter");
        let mut seen = std::collections::BTreeSet::new();
        for key in c
            .seats
            .into_iter()
            .chain(c.founders.iter().flat_map(|x| x.roles))
            .chain([c.issuer, c.gate])
        {
            ensure!(key != [0; 32] && seen.insert(key), "identity alias");
        }
        let mut keys: Vec<_> = (0..6)
            .map(|i| hex::encode(c.founders[i % 3].roles[i / 3]))
            .collect();
        keys.extend([hex::encode(c.gate), hex::encode(c.issuer)]);
        Ok(Self {
            charter: hex::encode(digest(c)),
            deployment: String::new(),
            gas: c.founders.each_ref().map(|x| hex::encode(x.roles[2])),
            keys,
            admission: hex::encode(c.nonce),

            generation: [0; 7],
            committee: c.seats.map(hex::encode),
            rev: 0,
            sequence: [0; 3],
            cash: vec![300, 0, 0],
            retained: vec![0; 3],
            escrow: 0,
            phase: "NEW".into(),
            jobs: vec![],
            expiry: 32,
            spend: vec![],
            paid: 0,
            revenue: 0,
            distribution: vec![],
        })
    }

    pub fn profile(&self) -> Result<Profile> {
        let mut raw = PREFIX.to_vec();
        raw.extend(encode(self)?);
        ensure!(raw.len() <= 16384, "state limit");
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
        let b: Self = serde_json::from_slice(p.raw.strip_prefix(PREFIX).context("domain")?)?;
        ensure!(b.profile()? == *p, "profile");
        Ok(b)
    }

    pub fn args(&self, p: &Packet) -> Result<Vec<Vec<u8>>> {
        let v = self.profile()?;
        let req = encode(p)?;
        ensure!(req.len() <= 4090, "packet limit");
        Ok(vec![
            bcs::to_bytes(&v.rev)?,
            bcs::to_bytes(&req)?,
            bcs::to_bytes(&v.raw)?,
            bcs::to_bytes(&v.cash)?,
            bcs::to_bytes(&v.retained)?,
            bcs::to_bytes(&v.escrow)?,
        ])
    }

    /// Recompute the segregated claims. Receivables are already in escrow.
    fn liabilities(&self) -> (u64, u64, u64) {
        let (mut locked, mut committed, mut loss) = (0, 0, 0);
        for j in &self.jobs {
            if j.live() {
                let [_, p, f, _] = j.terms;
                locked += u64::from(p + f + 4);
                committed += u64::from(f + 2);
                loss += u64::from((f + 2).saturating_sub(p));
            }
        }
        (locked, committed, loss)
    }

    fn debit(&mut self, k: usize, n: u64) -> Result<()> {
        self.cash[k] = self.cash[k].checked_sub(n).context("cash")?;
        Ok(())
    }

    pub fn next(&self, p: &Packet, now: u64) -> Result<Self> {
        let Packet(cmd, proof, payer) = p;
        let Command(net, end, gen, rev, operation, rows, data, charter) = cmd;
        ensure!(
            *rev == self.rev
                && self.rev < 128
                && *payer == 0
                && *gen == self.generation
                && charter == &self.charter
                && now < *end
                && end - now <= 120_000_000,
            "domain, revision or expiry"
        );
        canonical(net)?;
        ensure!(self.rev == 0 || net == &self.deployment, "deployment");
        let mut s = self.clone();
        s.rev += 1;
        s.sequence[0] += 1;
        let op = operation.as_str();
        let state = self.phase.as_str();
        let business = matches!(
            op,
            "reserve"
                | "authorize"
                | "start"
                | "transfer"
                | "deliver"
                | "complete"
                | "settle"
                | "cancel"
                | "expire"
                | "uncertain"
        );
        ensure!(
            business != rows.is_empty()
                && rows.len() <= 2
                && rows.windows(2).all(|x| x[0][0] < x[1][0]),
            "basket"
        );
        ensure!(
            matches!(op, "propose" | "deliver" | "complete") != data.is_empty(),
            "payload"
        );
        let mut need = std::collections::BTreeSet::<usize>::new();
        let board = [1usize, 7, 8];
        match (op, state) {
            ("propose", "NEW") => {
                let add: [String; 6] = serde_json::from_str(data)?;
                ensure!(
                    hex::encode(hash("admission", &add)?) == self.admission
                        && encode(&add)? == data.as_bytes(),
                    "roster"
                );
                for k in add {
                    canonical(&k)?;
                    ensure!(
                        !s.committee.contains(&k) && !s.keys.contains(&k) && !s.gas.contains(&k),
                        "duplicate member"
                    );
                    s.keys.push(k);
                }
                s.deployment = net.clone();
                s.cash = vec![180, 40, 15, 65];
                s.phase = "PROPOSED".into();
                need.extend([0, 1, 2, 10]);
            },
            ("negotiate", "PROPOSED") => {
                need.extend([10, 12]);
                s.cash[3] = 15;
                s.cash.push(50);
                s.phase = "NEGOTIATING".into()
            },
            ("ratify", "NEGOTIATING") => {
                need.extend(board);
                need.extend([0, 2, 12]);
                s.cash[4] = 10;
                s.cash.push(40);
                s.phase = "CAPITALIZING".into()
            },
            ("admit", "CAPITALIZING") if self.cash.len() == 6 => {
                need.extend(board);
                s.cash[5] = 20;
                s.cash.push(20);
            },
            ("activate", "CAPITALIZING") if self.cash.len() == 7 => {
                need.extend(board);
                s.debit(1, 8)?;
                s.debit(5, 4)?;
                s.debit(6, 4)?;
                s.cash.push(16);
                s.phase = "ACTIVE".into();
            },
            ("renew", "ACTIVE")
                if self.expiry == 32
                    && self.rev < 32
                    && self.escrow == 0
                    && self.revenue > self.paid =>
            {
                need.extend(board);
                s.expiry = 64;
            },
            ("pause_b" | "pause_f" | "pause_g", "ACTIVE" | "RESTRUCTURING") => {
                need.insert(match op {
                    "pause_b" => 1,
                    "pause_f" => 7,
                    _ => 8,
                });
                s.phase = "SUSPENDED".into()
            },
            ("resume", "SUSPENDED" | "RESTRUCTURING")
                if self.rev < self.expiry && !self.jobs.iter().any(|j| j.phase == "unknown") =>
            {
                need.extend(board);
                s.phase = "ACTIVE".into()
            },
            ("wind", "ACTIVE" | "RESTRUCTURING" | "SUSPENDED") => {
                need.extend(board);
                s.phase = "WINDING_DOWN".into()
            },
            ("close", "WINDING_DOWN") if self.escrow == 0 && !self.jobs.iter().any(Job::live) => {
                need.extend(board);
                let t = s.cash[7];
                let q = t / 4;
                s.distribution = vec![t - 2 * q, q, q];
                s.cash[7] = 0;
                s.cash[1] += t - 2 * q;
                s.cash[5] += q;
                s.cash[6] += q;
                for g in &mut s.generation {
                    *g += 1;
                }
                s.phase = "DISSOLVED".into()
            },
            ("advance", "ACTIVE" | "RESTRUCTURING" | "SUSPENDED" | "WINDING_DOWN")
                if (state == "ACTIVE" && self.rev < self.expiry)
                    || self
                        .jobs
                        .iter()
                        .any(|j| j.phase == "reserved" && self.rev - j.opened < 4) =>
            {
                need.extend(board);
            },
            ("reserve" | "authorize", "ACTIVE") if self.rev < self.expiry => {
                need.extend(board);
                need.extend([0, 12]);
                for &t in rows {
                    let [id, price, fee, provider] = t;
                    ensure!(
                        id < 64
                            && (10..=18).contains(&price)
                            && (6..=10).contains(&fee)
                            && (provider == 2 || provider == 3),
                        "mandate"
                    );
                    ensure!(
                        s.jobs.len() < 16
                            && s.jobs
                                .iter()
                                .all(|j| j.terms[0] != id && !(j.live() && j.terms[3] == provider)),
                        "capacity"
                    );
                    need.insert(signer(provider));
                    let cost = u64::from(fee) + 3;
                    s.debit(0, price.into())?;
                    s.debit(7, cost)?;
                    s.debit(provider as usize, 2)?;
                    ensure!(s.cash[7] >= 4, "liquidity");
                    s.cash[4] += 1;
                    s.paid += 1;
                    s.escrow += u64::from(price + fee + 4);
                    s.spend.push([s.rev, cost]);
                    ensure!(
                        s.spend
                            .iter()
                            .filter(|e| s.rev - e[0] < 8)
                            .map(|e| e[1])
                            .sum::<u64>()
                            <= 39,
                        "rolling budget"
                    );
                    let start = op == "authorize";
                    s.jobs.push(Job {
                        terms: t,
                        phase: if start { "started" } else { "reserved" }.into(),
                        receipt: String::new(),
                        opened: s.rev,
                        permit: if start { s.rev } else { 0 },
                        transferred: false,
                    });
                }
            },
            (_, "ACTIVE" | "SUSPENDED" | "RESTRUCTURING" | "WINDING_DOWN") if business => {
                for t in rows {
                    let i = s.jobs.iter().position(|j| j.terms == *t).context("terms")?;
                    let mut j = s.jobs[i].clone();
                    let [_, price, fee, provider] = *t;
                    let source = provider as usize;
                    let age = self.rev - j.opened;
                    match (op, j.phase.as_str()) {
                        ("transfer", "reserved")
                            if state == "ACTIVE" && provider == 2 && age < 4 && !j.transferred =>
                        {
                            ensure!(
                                rows.len() == 1
                                    && !s.jobs.iter().any(|x| x.live() && x.terms[3] == 3),
                                "D occupied"
                            );
                            // No execution capability exists before start. C and E signed this condition at reservation.
                            need.extend([0, 1, 3, 9, 10]);
                            s.debit(3, 2)?;
                            s.cash[2] += 2;
                            j.terms[3] = 3;
                            j.transferred = true;
                            s.generation[2] += 1;
                            s.generation[4] += 1;
                            s.phase = "RESTRUCTURING".into();
                        },
                        ("start", "reserved") if age < 4 => {
                            need.extend([1, signer(provider)]);
                            j.permit = s.rev;
                            j.phase = "started".into()
                        },
                        ("cancel" | "expire", "reserved") if op == "cancel" || age >= 4 => {
                            need.extend([0, 1, 3, 9]);
                            if op == "cancel" {
                                need.insert(signer(provider));
                            }
                            s.cash[0] += u64::from(price);
                            s.cash[7] += u64::from(fee + 2);
                            s.cash[source] += 2;
                            s.escrow -= u64::from(price + fee + 4);
                            j.phase = "cancelled".into()
                        },
                        ("uncertain", "started") => {
                            need.extend([3, 9]);
                            j.phase = "unknown".into();
                            if state != "WINDING_DOWN" {
                                s.phase = "SUSPENDED".into();
                            }
                        },
                        ("deliver" | "complete", "started" | "unknown")
                        | ("settle", "delivered") => {
                            if op != "settle" {
                                ensure!(rows.len() == 1, "artifact scope");
                                canonical(data)?;
                                need.extend([3, 6, 7, 8, 9, signer(provider)]);
                                j.receipt = data.clone();
                                j.phase = "delivered".into();
                            }
                            if op != "deliver" {
                                need.extend([0, 1]);
                                s.cash[7] += u64::from(price);
                                s.revenue += u64::from(price);
                                s.cash[source] += u64::from(fee + 2);
                                s.cash[5] += 1;
                                s.cash[6] += 1;
                                s.paid += u64::from(fee + 2);
                                s.escrow -= u64::from(price + fee + 4);
                                j.phase = "paid".into()
                            }
                        },
                        _ => bail!("no permit or unresolved evidence"),
                    }
                    s.jobs[i] = j;
                }
            },
            _ => bail!("charter"),
        }
        s.retained.resize(s.cash.len(), 0);
        let (claims, risk, loss) = s.liabilities();
        ensure!(
            claims == s.escrow
                && risk <= 26
                && s.paid + loss <= s.revenue + 6
                && s.cash.iter().sum::<u64>() + claims == 300,
            "exposure"
        );
        ensure!(s.rev < 128 || s.phase == "DISSOLVED", "retirement");
        let h = hash("intent", cmd)?;
        ensure!(
            !need.is_empty() && proof.len() == need.len(),
            "authorization count"
        );
        for (k, sig) in need.into_iter().zip(proof) {
            verify(&unhex(&s.keys[k])?, &h, &hex::decode(sig)?)?;
        }
        Ok(s)
    }
}
fn signer(provider: u16) -> usize {
    if provider == 2 {
        2
    } else {
        10
    }
}
impl Job {
    fn live(&self) -> bool {
        !matches!(self.phase.as_str(), "cancelled" | "paid")
    }
}
pub fn validate(p: &Profile, sender: Key, args: &[Vec<u8>], now: u64) -> Result<()> {
    ensure!(args.len() == 6 && args[1].len() < 4094, "ABI");
    let req: Packet = serde_json::from_slice(&bcs::from_bytes::<Vec<u8>>(&args[1])?)?;
    let before = Book::decode(p)?;
    let after = before.next(&req, now)?;
    ensure!(
        unhex(&before.gas[req.2 as usize])? == sender && after.args(&req)? == args,
        "commitment"
    );
    Ok(())
}
