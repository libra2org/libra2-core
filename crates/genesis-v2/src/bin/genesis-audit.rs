// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Read-only independent parity accounting. No call to State::apply, policy or driver.
use anyhow::{bail, ensure, Context, Result};
use genesis_v2::{digest, verify, Action, Key, Request, State, Status, DOMAIN, SERVICE};
use serde::Deserialize;
use std::{
    collections::BTreeSet,
    fs,
    io::{BufRead, BufReader},
    path::Path,
};

#[derive(Deserialize)]
struct Record {
    revision: u64,
    request_id: String,
    request: Request,
    state: String,
    post: String,
    event: Option<usize>,
}
fn audit(dir: &Path, pin: &str, tip: &str) -> Result<()> {
    let mut s: State = serde_json::from_slice(&fs::read(dir.join("genesis.json"))?)?;
    ensure!(
        hex::encode(digest(&s)) == pin
            && s.rev == 0
            && s.accounts.len() == 3
            && s.pending.is_none(),
        "genesis"
    );
    ensure!(
        s.charter.seats.iter().collect::<BTreeSet<_>>().len() == 7,
        "seat count"
    );
    let mut trace = BufReader::new(fs::File::open(dir.join("trace.jsonl"))?).lines();
    let mut cash = vec![300u64, 0, 0];
    let mut earned = vec![0u64; 3];
    let mut gens = vec![0u64; 3];
    let mut roots = vec![0usize, 1, 2];
    let mut sales = vec![0; 3];
    let mut buys = vec![0; 3];
    let mut funded = BTreeSet::new();
    let mut used = BTreeSet::new();
    let mut active = None::<(Key, usize, usize, u64, Vec<u64>, u8, Option<Key>)>;
    let mut results = [[0; 2]; 3];
    let mut elections = 0;
    let mut focus = false;
    let mut orders = 0;
    let mut paid = 0;
    let mut refunded = 0;
    let mut event = 1;
    let first: serde_json::Value = serde_json::from_str(&trace.next().context("genesis row")??)?;
    ensure!(
        first["cash"] == serde_json::json!(cash) && first["op"] == "genesis",
        "first row"
    );
    for line in BufReader::new(fs::File::open(dir.join("requests.jsonl"))?).lines() {
        let rec: Record = serde_json::from_str(&line?)?;
        let next: State = bcs::from_bytes(&hex::decode(rec.state)?)?;
        let t = &rec.request.intent;
        let i = t.actor as usize;
        let id = digest(t);
        ensure!(
            i < cash.len()
                && t.generation == gens[i]
                && t.sequence == s.rev + 1
                && t.expires == t.sequence
                && t.pre == digest(&s)
                && t.domain == digest(&(DOMAIN, &s.charter))
                && rec.request_id == hex::encode(id),
            "intent"
        );
        ensure!(
            next.rev == rec.revision
                && next.rev == t.sequence
                && next.charter == s.charter
                && next.tip == digest(&(s.tip, id))
                && rec.post == hex::encode(digest(&next)),
            "state chain"
        );
        let mut identities: Vec<_> = s.accounts.iter().map(|a| a.identity.clone()).collect();
        let role = |n: usize, r: usize| -> Result<Key> {
            let x = &s.accounts.get(n).context("member")?.identity;
            ensure!(
                x.status == Status::Active && x.until > s.rev && x.measurement == s.charter.policy,
                "role"
            );
            Ok(x.roles[r])
        };
        let mut keys = vec![role(i, 0)?];
        let op = match &t.action {
            Action::Open {
                seller,
                input,
                price,
                ..
            } => {
                let j = *seller as usize;
                ensure!(
                    active.is_none()
                        && j < cash.len()
                        && j != i
                        && *price == 9
                        && cash[i] >= 9
                        && (1..=32).contains(&input.len()),
                    "terms"
                );
                let reserve = earned[i].min(9);
                cash[i] -= 9;
                earned[i] -= reserve;
                orders += 1;
                active = Some((id, i, j, reserve, input.clone(), 2, None));
                "open"
            },
            Action::Claim { job } => {
                let j = active.as_mut().context("claim")?;
                ensure!(
                    *job == j.0 && i == j.2 && j.6.is_none() && used.insert(j.0),
                    "reuse"
                );
                j.6 = Some(id);
                keys = vec![role(i, 1)?];
                "claim"
            },
            Action::Deliver {
                job,
                output,
                receipt,
            } => {
                let (key, buyer, seller, _, mut inputs, _, claim) =
                    active.take().context("delivery")?;
                inputs.sort();
                ensure!(
                    job == &key && i == seller && claim.is_some() && output == &inputs,
                    "recipient or result"
                );
                let p = s.pending.as_ref().context("right")?;
                let scope = digest(&(
                    DOMAIN,
                    SERVICE,
                    s.charter.gate,
                    digest(&s),
                    p,
                    9u64,
                    gens[i],
                ));
                verify(&s.charter.gate, &digest(&(scope, output)), receipt)?;
                cash[seller] += 9;
                earned[seller] += 9;
                sales[seller] += 1;
                buys[buyer] += 1;
                paid += 1;
                results[roots[buyer]][0] += 1;
                results[roots[buyer]][1] += 1;
                keys = vec![role(i, 1)?];
                "deliver"
            },
            Action::Pulse { job, witness } => {
                let j = active.as_mut().context("pulse")?;
                keys.push(role(*witness as usize, 0)?);
                ensure!(
                    j.0 == *job && j.1 == i && roots[*witness as usize] != roots[i],
                    "clock"
                );
                j.5 -= 1;
                if j.5 == 0 {
                    cash[i] += 9;
                    earned[i] += j.3;
                    active = None;
                    refunded += 1;
                    results[roots[i]][1] += 1;
                }
                "pulse"
            },
            Action::Rotate(x) | Action::Spawn(x) => {
                keys.push(s.charter.issuer);
                keys.extend(x.roles);
                if matches!(t.action, Action::Rotate(_)) {
                    ensure!(
                        active.as_ref().is_some_and(|j| j.1 == i)
                            && buys[i] >= 2
                            && gens[i] == 0
                            && x.generation == 1,
                        "rotation"
                    );
                    identities[i] = x.clone();
                    gens[i] += 1;
                    "rotate"
                } else {
                    ensure!(
                        active.is_none()
                            && sales[i] >= 3
                            && buys[i] >= 1
                            && earned[i] >= 21
                            && funded.insert(i)
                            && roots.len() < 12,
                        "birth"
                    );
                    cash[i] -= 12;
                    earned[i] -= 12;
                    cash.push(12);
                    earned.push(0);
                    roots.push(roots[i]);
                    sales.push(0);
                    buys.push(0);
                    gens.push(0);
                    identities.push(x.clone());
                    "spawn"
                }
            },
            Action::Elect {
                seats,
                focus: votes,
            } => {
                ensure!(
                    orders == 30 * (elections + 1) && i == seats[0] as usize && active.is_none(),
                    "timing"
                );
                keys.clear();
                for root in 0..3 {
                    let family: Vec<_> = (0..roots.len()).filter(|&j| roots[j] == root).collect();
                    let seat = family[elections % family.len()];
                    ensure!(
                        seats[root] as usize == seat
                            && votes[root] == (results[root][0] * 10 < results[root][1] * 9),
                        "ballot"
                    );
                    keys.push(role(seat, 2)?);
                }
                focus = votes.iter().filter(|f| **f).count() >= 2;
                elections += 1;
                results = [[0; 2]; 3];
                "elect"
            },
            _ => bail!("outside parity profile"),
        };
        ensure!(keys.len() == rec.request.signatures.len(), "signers");
        for (key, sig) in keys.iter().zip(&rec.request.signatures) {
            verify(key, &id, sig)?;
        }
        let escrow = if active.is_some() { 9 } else { 0 };
        ensure!(
            cash.iter().sum::<u64>() + escrow == 300
                && next.accounts.len() == cash.len()
                && next.focus == focus
                && next.orders == orders as u64,
            "invariant"
        );
        for (j, a) in next.accounts.iter().enumerate() {
            ensure!(
                a.cash == cash[j]
                    && a.retained == earned[j]
                    && a.root as usize == roots[j]
                    && a.identity == identities[j]
                    && a.buys == buys[j]
                    && a.wins == sales[j]
                    && a.child == funded.contains(&j),
                "agent {j} at {}",
                rec.revision
            );
        }
        ensure!(
            next.pending.as_ref().map(|p| (
                p.id,
                p.buyer as usize,
                p.seller as usize,
                p.earned,
                p.values.clone(),
                p.left,
                p.claim
            )) == active,
            "escrow ownership"
        );
        if op != "claim" {
            event += 1;
            let v: serde_json::Value =
                serde_json::from_str(&trace.next().context("missing row")??)?;
            ensure!(
                rec.event == Some(event)
                    && v["event"] == event
                    && v["actor"] == i
                    && v["op"] == op
                    && v["cash"] == serde_json::json!(cash)
                    && v["retained"] == serde_json::json!(earned)
                    && v["escrow"] == escrow
                    && v["rotations"] == serde_json::json!(gens)
                    && v["profile"] == if focus { "focus" } else { "explore" },
                "projection {event}"
            );
            if op == "deliver" {
                ensure!(v["seller"] == i, "redirected payment");
            }
        } else {
            ensure!(rec.event.is_none(), "claim projection");
        }
        s = next;
    }
    ensure!(
        active.is_none()
            && trace.next().is_none()
            && hex::encode(digest(&s)) == tip
            && s == serde_json::from_slice(&fs::read(dir.join("final.json"))?)?,
        "terminal checkpoint"
    );
    println!("independent accounting: {} revisions, {event} events, {paid} paid, {refunded} refunded, {elections} elections, {} births, cash {cash:?}",s.rev,funded.len());
    Ok(())
}
fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().collect();
    ensure!(
        args.len() == 4,
        "genesis-audit DIR GENESIS_DIGEST TERMINAL_DIGEST"
    );
    audit(Path::new(&args[1]), &args[2], &args[3])
}
