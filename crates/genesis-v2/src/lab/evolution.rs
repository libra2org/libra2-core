// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Opt-in 090. Only admitted keys can authorize a bounded resource transition.
//! Every authorization binds to a single finalized revision. Economic rights
//! cannot be detached from their beneficiary, stock, term or escrow.
use super::production::{encode, unhex};
use crate::{digest, verify, Charter, Key, Profile};
use anyhow::{bail, ensure, Context, Result};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

pub const PREFIX: &[u8] = b"L2-EVOLUTION-090";
pub fn policy() -> Key {
    digest(&("LIBRA2/evolution/090", include_str!("evolution.rs")))
}
pub fn hash<T: Serialize>(tag: &str, v: &T) -> Result<Key> {
    let mut h = Sha256::new();
    h.update(b"LIBRA2/090/");
    h.update(tag);
    h.update([0]);
    h.update(encode(v)?);
    Ok(h.finalize().into())
}

// Demand, customer, width, height, material, due, rotation, price, stock, firm.
// A signed pair shares one sheet. A later acceptance scopes to one output.
pub type Terms = [u16; 10];
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Job {
    pub terms: Terms,
    pub phase: String,
    pub artifact: String,
    pub permit: u64,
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
    pub org: u16,
    pub closed: u16,
    pub earnings: u64,
    pub distributions: Vec<[u64; 3]>,
    pub paused: bool,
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
            org: 0,
            closed: 0,
            earnings: 0,
            distributions: vec![],
            paused: false,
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

    fn debit(&mut self, k: usize, n: u64) -> Result<()> {
        self.cash[k] = self.cash[k].checked_sub(n).context("cash")?;
        Ok(())
    }

    pub fn next(&self, p: &Packet, now: u64) -> Result<Self> {
        let Packet(cmd, proof, payer) = p;
        let Command(net, end, gen, rev, operation, rows, data, charter) = cmd;
        ensure!(
            *rev == self.rev
                && self.rev < 256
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

        // Up to 32 pending outputs can still start/cancel, dispute, deliver and
        // settle. Preserve room for resume, wind-down and final distribution.
        if self.rev >= 120 {
            ensure!(
                matches!(
                    op,
                    "start"
                        | "cancel"
                        | "deliver"
                        | "pay"
                        | "dispute"
                        | "resume"
                        | "wind"
                        | "close"
                ),
                "drain only"
            );
        }
        let mut need = std::collections::BTreeSet::<usize>::new();
        let board = [2usize, 7, 8];
        let allocation = [110u64, 110, 30, 20, 10, 10, 10, 0];
        let opening = matches!(op, "reserve" | "bind");
        ensure!(
            rows.len() <= 2 && rows.windows(2).all(|w| w[0][1] < w[1][1]),
            "owners"
        );
        ensure!(
            matches!(op, "enroll" | "reserve" | "bind") != data.is_empty(),
            "data"
        );
        if self.rev < 5 {
            ensure!(rows.is_empty(), "inactive");
            if self.rev == 0 {
                ensure!(op == "enroll", "enroll first");
                let extra: [String; 6] = serde_json::from_str(data)?;
                ensure!(
                    encode(&extra)? == data.as_bytes()
                        && self.admission == hex::encode(hash("admission", &extra)?),
                    "roster"
                );
                for k in extra {
                    canonical(&k)?;
                    ensure!(
                        !s.committee.contains(&k) && !s.keys.contains(&k) && !s.gas.contains(&k),
                        "identity"
                    );
                    s.keys.push(k);
                }
                s.deployment = net.clone();
                s.phase = "ENROLLING".into();
                need.extend([0, 1, 2, 7, 8, 10, 12]);
            } else {
                ensure!(op == "fund", "funding");
                need.extend([0, 1, 2]);
            }
            let n = self.rev as usize + 3;
            s.cash = allocation[..n].to_vec();
            s.cash.push(allocation[n..].iter().sum());
            if s.rev == 5 {
                s.phase = "OPEN".into();
            }
        } else if rows.is_empty() {
            need.extend(board);
            match (op, state) {
                ("form", "OPEN") if !s.paused && s.closed < 8 && s.cash[7] == 0 => {
                    s.org = s.closed + 1;
                    for member in [2, 5, 6] {
                        s.debit(member, 2)?;
                        s.cash[7] += 2;
                    }
                    s.phase = "ACTIVE".into();
                    s.generation[5] += 1;
                    s.generation[6] += 1;
                    s.earnings = 0;
                },
                ("wind", "ACTIVE") => s.phase = "WINDING".into(),
                ("close", "WINDING") => {
                    ensure!(
                        !s.jobs.iter().any(|j| j.terms[9] == s.org && j.live()),
                        "liability"
                    );
                    let part = s.cash[7] / 3;
                    let distribution = [s.cash[7] - 2 * part, part, part];
                    for (member, value) in [2, 5, 6].into_iter().zip(distribution) {
                        s.cash[member] += value;
                    }
                    s.cash[7] = 0;
                    s.distributions.push(distribution);
                    s.phase = "OPEN".into();
                    s.closed = s.org;
                    s.org = 0;
                },
                ("pause", _) if !s.paused => {
                    s.paused = true;
                    need.clear();
                    need.insert(7);
                },
                ("resume", _) if s.paused => s.paused = false,
                _ => bail!("lifecycle"),
            }
        } else if opening {
            canonical(data)?;
            let sheet = rows[0][8];
            ensure!(
                !s.paused
                    && self.jobs.len() + rows.len() <= 32
                    && sheet > 0
                    && !self.jobs.iter().any(|j| j.terms[8] == sheet),
                "unique stock"
            );
            let firm = rows[0][9];
            if firm != 0 {
                ensure!(state == "ACTIVE" && firm == self.org, "retired enterprise");
                need.extend(board);
            }
            let mut area = 0u32;
            for t in rows {
                let [id, owner, w, h, material, due, rotate, price, stock, org] = *t;
                ensure!(
                    owner < 2
                        && w > 0
                        && h > 0
                        && rotate <= 1
                        && ((w <= 12 && h <= 10) || (rotate == 1 && h <= 12 && w <= 10))
                        && material < 16
                        && (2..=100).contains(&due),
                    "requirements"
                );
                ensure!(
                    stock == sheet
                        && material == rows[0][4]
                        && firm == org
                        && !s.jobs.iter().any(|j| j.terms[0] == id),
                    "duplicate or incompatible"
                );
                area += u32::from(w) * u32::from(h);
                ensure!(
                    if rows.len() == 2 {
                        price == 5
                    } else {
                        matches!(price, 9 | 10)
                    },
                    "tariff"
                );
                if price == 10 {
                    need.insert(10);
                }
                need.extend([owner as usize, 2, 3, 9]);
                s.debit(owner as usize, u64::from(price))?;
                ensure!(s.cash[owner as usize] >= 4, "reserve");
                s.escrow += u64::from(price);
                s.jobs.push(Job {
                    terms: *t,
                    phase: if op == "bind" { "started" } else { "reserved" }.into(),
                    artifact: data.clone(),
                    permit: if op == "bind" { s.rev } else { 0 },
                });
            }
            ensure!(area <= 120, "stock area");
            if let [x, y] = rows.as_slice() {
                ensure!(x[5].max(y[5]) >= 3, "cut deadline");
                let fits = |r: &Terms| [(r[2], r[3]), (r[3], r[2])];
                ensure!(
                    fits(x).iter().take(1 + x[6] as usize).any(|&(a, b)| {
                        fits(y).iter().take(1 + y[6] as usize).any(|&(c, d)| {
                            a.max(c) <= 12 && b.max(d) <= 10 && (a + c <= 12 || b + d <= 10)
                        })
                    }),
                    "incompatible cuts"
                );
            }
        } else {
            let sheet = rows[0][8];
            ensure!(rows.iter().all(|t| t[8] == sheet), "same effect");
            if matches!(op, "start" | "cancel") {
                ensure!(
                    s.jobs.iter().filter(|j| j.terms[8] == sheet).count() == rows.len(),
                    "joint prerequisites"
                );
            }
            for t in rows {
                let j = s
                    .jobs
                    .iter_mut()
                    .find(|j| j.terms == *t)
                    .context("no demand")?;
                let buyer = t[1] as usize;
                let price = u64::from(t[7]);
                match (op, j.phase.as_str()) {
                    ("start", "reserved") if !s.paused && (t[9] == 0 || state == "ACTIVE") => {
                        need.extend([buyer, 2, 3, 9]);
                        j.permit = s.rev;
                        j.phase = "started".into()
                    },
                    ("cancel", "reserved") => {
                        need.extend([buyer, 2, 3, 9]);
                        s.cash[buyer] += price;
                        s.escrow -= price;
                        j.phase = "cancelled".into()
                    },
                    ("dispute", "started" | "delivered") => {
                        need.insert(buyer);
                        j.phase = "disputed".into()
                    },
                    ("deliver", "started") => {
                        need.extend([2, 3, 9]);
                        j.phase = "delivered".into()
                    },
                    ("pay", "started" | "delivered" | "disputed") => {
                        ensure!(j.permit != 0, "permit");
                        need.extend([buyer, 2, 3, 9]);
                        let retained = u64::from(t[9] != 0);
                        let partner = u64::from(price == 10);
                        if retained > 0 {
                            ensure!(s.org == t[9], "namespace");
                            s.earnings += 1;
                            s.cash[7] += 1;
                        }
                        if partner > 0 {
                            need.insert(10);
                            s.cash[3] += partner;
                        }
                        s.escrow -= price;
                        s.cash[2] += price - partner - retained;
                        j.phase = "paid".into()
                    },
                    _ => bail!("invalid claim"),
                }
            }
        }
        s.retained.resize(s.cash.len(), 0);
        let outstanding: u64 = s
            .jobs
            .iter()
            .filter(|j| j.live())
            .map(|j| u64::from(j.terms[7]))
            .sum();
        ensure!(
            outstanding == s.escrow
                && s.escrow <= 40
                && s.cash.iter().sum::<u64>() + s.escrow == 300,
            "exposure"
        );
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
