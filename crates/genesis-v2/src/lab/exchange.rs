// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Opt-in 070. Only admitted keys can authorize a bounded resource transition.
//! Every authorization binds to a single finalized revision. Economic rights
//! cannot be detached from their beneficiary, stock, term or escrow.
use super::production::{encode, unhex};
use crate::{digest, verify, Charter, Key, Profile};
use anyhow::{bail, ensure, Context, Result};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

pub const PREFIX: &[u8] = b"L2-EXCHANGE-070";
pub fn policy() -> Key {
    digest(&("LIBRA2/exchange/070", include_str!("exchange.rs")))
}
pub fn hash<T: Serialize>(tag: &str, v: &T) -> Result<Key> {
    let mut h = Sha256::new();
    h.update(b"LIBRA2/070/");
    h.update(tag);
    h.update([0]);
    h.update(encode(v)?);
    Ok(h.finalize().into())
}
// order, buyer, stock, stock version, lane, first tick, fee, bond, premium, standby fee.
// Lane j owns B[j] during [start,start+3) and optionally C[j] through start+5.
// Every lane has unit capacity. Orders and windows cannot be reissued.
pub type Terms = [u16; 10];
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Job {
    pub terms: Terms,
    pub phase: String,
    pub paid: u8,
    pub applied: bool,
    /// Per-attempt issuance revision, owner generation and first permissible tick.
    pub permits: [[u64; 4]; 2],
    pub supplier: u16,
    pub price: u16,
    pub right: u64,
    pub specialist: bool,
    pub transferred: bool,
    pub incident: bool,
    pub earned: [u64; 2],
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Command(
    pub String,
    pub u64,
    pub [u64; 5],
    pub u16,
    pub String,
    pub Vec<Terms>,
    pub String,
    pub u64,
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
    pub generation: [u64; 5],
    pub changed: Vec<(usize, u64, u16)>,
    pub committee: [String; 7],
    pub revoked: [bool; 5],
    pub retired: Vec<String>,
    pub rev: u64,
    pub sequence: [u64; 3],
    pub cash: Vec<u64>,
    pub retained: Vec<u64>,
    pub escrow: u64,
    pub tick: u16,
    pub mode: String,
    pub jobs: Vec<Job>,
    pub version: [u16; 32],
}
fn canonical(k: &str) -> Result<()> {
    let key = unhex(k)?;
    ensure!(key != [0; 32] && hex::encode(key) == k, "invalid key");
    Ok(())
}
// Bits 0..3 select the primary lane, bits 4..5 the original standby.
// Bit 6 is C's explicit conditional release to D assisted by E.
fn standby(t: Terms) -> usize {
    2 + usize::from((t[4] & 63) / 16)
}
fn owner(i: usize) -> usize {
    [0, 1, 2, 10, 12][i]
}
impl Book {
    // Each supplier has two simultaneous reservations in this profile.
    // Validate the installed calendar once, including both legs of a swap.
    fn calendar(&self) -> Result<()> {
        for at in self.tick..=self.tick + 5 {
            let mut used = [0; 5];
            for j in &self.jobs {
                if j.supplier != 0
                    && at >= j.terms[5]
                    && at < j.terms[5] + 5
                    && !matches!(j.phase.as_str(), "accepted" | "unfinished" | "uncut")
                {
                    let n = &mut used[usize::from(j.supplier)];
                    *n += 1;
                    ensure!(*n <= 2, "standby capacity");
                    if j.specialist {
                        used[4] += 1;
                        ensure!(used[4] <= 2, "specialist capacity");
                    }
                }
            }
        }
        Ok(())
    }

    fn exchange(&mut self, terms: &[Terms], extra: &str, required: &mut [bool; 14]) -> Result<()> {
        // Tuple is (old right, seller, new supplier, exercise price).
        let changes: Vec<[u64; 4]> = serde_json::from_str(extra)?;
        ensure!(
            !terms.is_empty()
                && terms.len() == changes.len()
                && serde_json::to_string(&changes)? == extra,
            "changes"
        );
        for (t, [right, from, to, price]) in terms.iter().zip(changes) {
            let j = self
                .jobs
                .iter_mut()
                .find(|j| &j.terms == t)
                .context("unknown order")?;
            ensure!(
                !j.incident
                    && matches!(j.phase.as_str(), "reserved" | "primary" | "unknown_B")
                    && self.tick < t[5] + 5
                    && (j.phase != "reserved" || self.tick < t[5] + 2)
                    && j.right == right
                    && u64::from(j.supplier) == from
                    && from >= 2
                    && from != to
                    && (2..self.cash.len() as u64).contains(&to)
                    && (1..=u64::from(t[6].min(9))).contains(&price),
                "right, deadline or ceiling"
            );
            for k in [t[1] as usize, from as usize, to as usize] {
                required[owner(k)] = true;
            }
            j.supplier = to as u16;
            j.right = self.rev;
            j.price = price as u16;
            j.transferred = true;
        }
        Ok(())
    }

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
            generation: [0; 5],
            changed: vec![],
            committee: c.seats.map(hex::encode),
            revoked: [false; 5],
            retired: vec![],
            rev: 0,
            sequence: [0; 3],
            cash: vec![300, 0, 0],
            retained: vec![0; 3],
            escrow: 0,
            tick: 0,
            mode: String::new(),
            jobs: vec![],
            version: [0; 32],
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

    fn lock(&mut self, i: usize, v: u64) -> Result<u64> {
        ensure!(self.cash[i] >= v, "insufficient cash");
        let r = v.min(self.retained[i]);
        self.cash[i] -= v;
        self.retained[i] -= r;
        self.escrow += v;
        Ok(r)
    }

    fn release(&mut self, i: usize, v: u64, r: u64) -> Result<()> {
        self.escrow = self.escrow.checked_sub(v).context("escrow")?;
        self.cash[i] += v;
        self.retained[i] += r;
        Ok(())
    }

    fn reserve(&mut self, t: Terms, required: &mut [bool; 14]) -> Result<()> {
        let [id, b, stock, version, lane, start, fee, bond, premium, alt] = t;
        let buyer = b as usize;
        ensure!(
            id < 32
                && stock < 32
                && (lane < 48 || (64..80).contains(&lane) && alt >= 2)
                && standby(t) < self.cash.len()
                && start == self.tick
                && start <= 507
                && ((b == 0 && stock < 31) || (b == 2 && stock == 31 && alt == 0)),
            "scope"
        );
        ensure!(
            self.version[stock as usize] == version
                && self
                    .jobs
                    .iter()
                    .all(|j| j.terms[0] != id && (j.terms[2] != stock || j.phase == "uncut")),
            "spent stock or order"
        );
        ensure!(
            (1..=12).contains(&fee)
                && (1..=6).contains(&bond)
                && ((alt == 0 && premium == 0)
                    || ((1..=fee).contains(&alt) && (1..=3).contains(&premium))),
            "prices"
        );
        ensure!(lane < 16 || (alt > 0 && self.mode == "live"), "standby");
        if self.mode == "fixture" {
            ensure!(
                fee == 12 && bond == 6 && ((b == 0 && premium == 1 && alt == 9) || b == 2),
                "fixture terms"
            );
        }
        for j in &self.jobs {
            ensure!(!j.incident || j.terms[4] % 16 != lane % 16, "incident hold");
            if j.terms[4] % 16 == lane % 16 {
                ensure!(
                    start >= j.terms[5] + 3
                        && (alt == 0 || j.terms[9] == 0 || start >= j.terms[5] + 5),
                    "slot conflict"
                );
            }
        }
        required[buyer] = true;
        required[1] = true;
        if alt > 0 {
            required[owner(standby(t))] = true;
        }
        self.version[stock as usize] += 1;
        self.lock(buyer, premium.into())?;
        self.release(standby(t), premium.into(), premium.into())?;
        let earned = [self.lock(buyer, fee.into())?, self.lock(1, bond.into())?];
        self.jobs.push(Job {
            terms: t,
            supplier: if alt == 0 { 0 } else { standby(t) as u16 },
            right: self.rev,
            price: alt,
            specialist: false,
            transferred: false,
            phase: "reserved".into(),
            paid: 0,
            applied: false,
            permits: [[0; 4]; 2],
            incident: false,
            earned,
        });
        Ok(())
    }

    fn step(&mut self, t: Terms, op: &str, required: &mut [bool; 14]) -> Result<()> {
        let idx = self
            .jobs
            .iter()
            .position(|j| j.terms == t)
            .context("unknown terms")?;
        let mut j = self.jobs[idx].clone();
        let buyer = t[1] as usize;
        let time = self.tick.checked_sub(t[5]).context("time")?;
        let fee = u64::from(t[6]);
        let bond = u64::from(t[7]);
        let alt = u64::from(j.price);
        if op == "rescue" {
            ensure!(
                self.cash.len() == 5
                    && t[4] & 64 != 0
                    && j.supplier == 2
                    && j.price >= 2
                    && time < 5
                    && !self.revoked[2],
                "no contingency"
            );
            // C consents to exactly this release when signing the reservation.
            // Any subsequent assignment invalidates the original concession.
            ensure!(
                j.right <= j.permits[0][0] && j.price == t[9] && !j.transferred,
                "release invalid"
            );
            for k in [buyer, 10, 12] {
                required[k] = true;
            }
            j.supplier = 3;
            j.specialist = true;
            j.right = self.rev;
        }
        let alt_id = usize::from(j.supplier);
        ensure!(!j.incident, "incident hold");
        if op == "cancel" {
            required[buyer] = true;
            required[1] = true;
            if alt > 0 {
                required[owner(alt_id)] = true;
            }
        } else if op == "apply" {
            required[6] = true;
        } else if op.starts_with("unknown_") {
            required[8] = true;
        } else if !op.starts_with("incident_") {
            required[3] = true;
            required[9] = true;
        }
        match (op, j.phase.as_str()) {
            ("cut", "reserved") if time < 2 => {
                required[4] = true;
                j.permits[0] = [self.rev, self.generation[1], self.tick.into(), 1];
                j.phase = "primary".into();
            },
            ("cancel", "reserved") | ("expire_uncut", "reserved")
                if op == "cancel" || time >= 2 =>
            {
                self.release(buyer, fee, j.earned[0])?;
                self.release(1, bond, j.earned[1])?;
                j.phase = "uncut".into();
            },
            ("handoff" | "rescue", "primary" | "unknown_B") if time >= 3 => {
                self.release(1, bond, j.earned[1])?;
                if alt == 0 || time >= 5 {
                    self.release(buyer, fee, j.earned[0])?;
                    j.phase = "unfinished".into();
                } else {
                    required[owner(alt_id) + if alt_id == 2 { 3 } else { 1 }] = true;
                    j.permits[1] = [
                        self.rev,
                        self.generation[alt_id],
                        self.tick.into(),
                        alt_id as u64,
                    ];
                    j.phase = "backup".into();
                }
            },
            ("unknown_B", "primary") | ("unknown_C", "backup") => j.phase = op.into(),
            ("finish_B", "primary" | "unknown_B") => {
                self.release(1, fee + bond, fee + j.earned[1])?;
                j.phase = "accepted".into();
                j.paid = 1;
            },
            ("finish_C", "backup" | "unknown_C") => {
                let share = u64::from(j.specialist);
                if share > 0 {
                    self.release(4, share, share)?;
                }
                self.release(alt_id, alt - share, alt - share)?;
                self.release(buyer, fee - alt, j.earned[0].saturating_sub(alt))?;
                j.phase = "accepted".into();
                j.paid = alt_id as u8;
            },
            ("expire_cut", "backup" | "unknown_C") if time >= 5 => {
                self.release(buyer, fee, j.earned[0])?;
                j.phase = "unfinished".into();
            },
            ("incident_B" | "incident_reverse_B" | "incident_C" | "incident_reverse_C", _) => {
                j.incident = true
            },
            ("apply", "accepted") if !j.applied => j.applied = true,
            _ => bail!("stage or fence"),
        }
        self.jobs[idx] = j;
        Ok(())
    }

    pub fn next(&self, p: &Packet, now: u64) -> Result<Self> {
        let Packet(cmd, sigs, payer) = p;
        let Command(net, until, g, tick, op, terms, extra, base) = cmd;
        ensure!(*base == self.rev, "stale nonce");
        let i = *payer as usize;
        ensure!(
            i < 3
                && !self.revoked[i]
                && self.rev < 1024
                && *until > now
                && until - now <= 120_000_000,
            "payer, quota or expiry"
        );
        ensure!(
            self.generation == *g
                && self.tick == *tick
                && (self.rev == 0 || *net == self.deployment),
            "deployment, generation or tick"
        );
        ensure!(
            terms.len() <= 16 && terms.windows(2).all(|p| p[0][0] < p[1][0]),
            "canonical job set"
        );
        let mut s = self.clone();
        let mut required = [false; 14];
        let mut additional = None;
        s.rev += 1;
        s.sequence[i] += 1;
        match op.as_str() {
            "open" if self.rev == 0 => {
                canonical(net)?;
                ensure!(terms.is_empty(), "bootstrap");
                let (mode, data) = extra.split_once('/').context("enrollment")?;
                let add: [String; 6] = serde_json::from_str(data)?;
                ensure!(
                    hex::encode(hash("admission", &add)?) == self.admission,
                    "admission"
                );
                for k in add {
                    canonical(&k)?;
                    ensure!(
                        !s.committee.contains(&k) && !s.keys.contains(&k) && !s.gas.contains(&k),
                        "aliased principal"
                    );
                    s.keys.push(k);
                }
                s.cash = match mode {
                    "fixture" => vec![100; 3],
                    "live" => {
                        s.retained.push(0);
                        required[10] = true;
                        vec![240, 30, 15, 15]
                    },
                    _ => bail!("allocation"),
                };
                s.deployment = net.clone();
                s.mode = mode.into();
                required[..3].fill(true);
            },
            _ if self.rev == 0 => bail!("inactive"),
            "admit" => {
                ensure!(
                    self.mode == "live" && self.rev == 1 && terms.is_empty() && extra.is_empty(),
                    "enrollment"
                );
                for k in [7, 10, 12] {
                    required[k] = true;
                }
                s.cash[3] -= 5;
                s.cash.push(5);
                s.retained.push(0);
            },
            "swap" => s.exchange(terms, extra, &mut required)?,
            "tick" => {
                let advance: u16 = extra.parse()?;
                ensure!(
                    terms.is_empty() && (1..=3).contains(&advance) && self.tick + advance <= 512,
                    "clock"
                );
                required[8] = true;
                s.tick += advance;
            },
            "rotate" | "revoke" => {
                ensure!(
                    terms.is_empty() && self.retired.len() < 16,
                    "lifecycle limit"
                );
                let (who, new) = extra.split_once('/').context("target")?;
                let id: usize = who.parse()?;
                ensure!(
                    id < self.cash.len() && !self.revoked[id] && id.to_string() == who,
                    "target"
                );
                required[7] = true;
                if op == "rotate" {
                    canonical(new)?;
                    ensure!(
                        !self
                            .keys
                            .iter()
                            .chain(&self.committee)
                            .chain(&self.retired)
                            .chain(&self.gas)
                            .any(|k| k == new),
                        "alias"
                    );
                    required[owner(id)] = true;
                    additional = Some(new);
                    s.keys[owner(id)] = new.into();
                } else {
                    ensure!(
                        new.is_empty()
                            && (id >= 3 || self.revoked[..3].iter().filter(|r| !**r).count() > 1),
                        "last keeper"
                    );
                    s.revoked[id] = true;
                }
                s.retired.push(self.keys[owner(id)].clone());
                s.changed.push((id, s.generation[id], self.tick));
                s.generation[id] += 1;
            },
            "vote" => {
                ensure!(
                    terms.is_empty() && extra == self.rev.to_string().as_str(),
                    "stale vote"
                );
                required[..3].fill(true);
            },
            _ => {
                ensure!(!terms.is_empty(), "task scope");
                for t in terms {
                    if op == "reserve" || op == "commission" {
                        s.reserve(*t, &mut required)?;
                        if op == "commission" {
                            s.step(*t, "cut", &mut required)?;
                        }
                    } else {
                        s.step(*t, op, &mut required)?;
                    }
                }
            },
        }
        s.calendar()?;
        let h = hash("intent", cmd)?;
        let mut proof = sigs.iter();
        for (k, key) in s.keys.iter().enumerate() {
            if required[k] {
                if let Some(id) = match k {
                    0..=2 => Some(k),
                    4 | 5 => Some(k - 3),
                    10 | 11 => Some(3),
                    12 | 13 => Some(4),
                    _ => None,
                } {
                    ensure!(!self.revoked[id], "revoked");
                }
                verify(
                    &unhex(self.keys.get(k).unwrap_or(key))?,
                    &h,
                    &hex::decode(proof.next().context("missing consent")?)?,
                )?;
            }
        }
        match op.as_str() {
            "finish_B" | "finish_C" | "handoff" | "rescue" | "expire_cut" | "incident_B"
            | "incident_reverse_B" | "incident_C" | "incident_reverse_C" => {
                let second = matches!(
                    op.as_str(),
                    "finish_C" | "expire_cut" | "incident_C" | "incident_reverse_C"
                );
                let incident = op.starts_with("incident");
                let span: [u16; 4] = serde_json::from_str(extra)?;
                ensure!(
                    span[2] == 0 && span[3] == if second { 2 } else { 1 },
                    "buffers or sequence"
                );
                let attempt = second as usize;
                let mut permits = vec![];
                for t in terms {
                    let j = self
                        .jobs
                        .iter()
                        .find(|j| j.terms == *t)
                        .context("missing permit")?;
                    let permit = j.permits[attempt];
                    ensure!(permit[0] > 0 && permit[2] == u64::from(span[0]), "permit");
                    permits.push(&j.permits[..=attempt]);
                }
                // Both witnesses endorse immutable facts. Their separate current
                // consents bind arrival, while the receipt binds execution time and permit.
                for source in [3, 9] {
                    let absent = matches!(op.as_str(), "handoff" | "rescue" | "expire_cut")
                        || (incident
                            && source
                                == if op.starts_with("incident_reverse") {
                                    3
                                } else {
                                    9
                                });
                    let mut interval = span;
                    if incident && absent {
                        interval[1] = terms[0][5] + if second { 5 } else { 3 };
                    }
                    for (t, ps) in terms.iter().zip(&permits) {
                        let end = t[5] + if second { 5 } else { 3 };
                        let id = ps[attempt][3] as usize;
                        ensure!(
                            interval[1] <= self.tick && interval[0] <= interval[1],
                            "future"
                        );
                        if absent {
                            ensure!(interval[1] == end, "partial fence");
                        } else {
                            ensure!(
                                interval[1] < end
                                    && (self.generation[id] == ps[attempt][1]
                                        || self.changed.iter().any(|(k, g, at)| *k == id
                                            && *g == ps[attempt][1]
                                            && interval[1] < *at)),
                                "invalid execution window"
                            );
                        }
                    }
                    let fact = hash(
                        "journal",
                        &(
                            net,
                            &self.charter,
                            if absent {
                                "drained-fence"
                            } else {
                                "finished-part"
                            },
                            terms,
                            &permits,
                            interval,
                        ),
                    )?;
                    verify(
                        &unhex(&self.keys[source])?,
                        &fact,
                        &hex::decode(proof.next().context("missing receipt")?)?,
                    )?;
                }
            },
            "swap" | "open" | "rotate" | "revoke" | "vote" | "tick" => (),
            _ => ensure!(extra.is_empty(), "unexpected payload"),
        }
        if let Some(key) = additional {
            verify(
                &unhex(key)?,
                &h,
                &hex::decode(proof.next().context("new key")?)?,
            )?;
        }
        ensure!(proof.next().is_none(), "extra authority");
        // Every job can still need a cut, two quarantines, handoff, confirmation,
        // and use. Keep all remaining clock ticks available, even during admin work.
        let mut remaining = 0;
        for j in &s.jobs {
            remaining += match j.phase.as_str() {
                "reserved" => 6,
                "primary" => 5,
                "unknown_B" => 4,
                "backup" => 3,
                "unknown_C" => 2,
                "accepted" if !j.applied => 1,
                _ => 0,
            };
        }
        ensure!(
            s.rev + remaining + u64::from(512 - s.tick) <= 1024,
            "close reserve"
        );
        ensure!(
            s.cash.iter().sum::<u64>() + s.escrow == 300
                && s.retained.iter().zip(&s.cash).all(|(a, b)| a <= b),
            "supply"
        );
        Ok(s)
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
