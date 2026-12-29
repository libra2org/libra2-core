// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Offline driver. A signed host checkpoint is explicitly not a BFT ledger proof.
use super::*;
use ed25519_dalek::{Keypair, Signer};
use fs2::FileExt;
use rand::rngs::OsRng;
use serde_json::{json, Value};
use std::{
    fs::{self, File, OpenOptions},
    io::{BufRead, BufReader, Read, Write},
    path::Path,
    process::{Child, ChildStdin, ChildStdout, Command, Stdio},
};

pub fn keypair() -> Keypair {
    Keypair::generate(&mut OsRng)
}
fn public(k: &Keypair) -> Key {
    k.public.to_bytes()
}
fn sign(k: &Keypair, m: &Key) -> Vec<u8> {
    k.sign(m).to_bytes().to_vec()
}
pub struct Worker([Keypair; 3]);
impl Worker {
    fn new() -> Self {
        Self(std::array::from_fn(|_| keypair()))
    }
    fn identity(&self, generation: u64) -> Identity {
        Identity {
            roles: self.0.each_ref().map(public),
            generation,
            until: 8000,
            measurement: measurement(),
            status: Status::Active,
        }
    }
}
pub struct Agents {
    workers: Vec<Worker>,
    issuer: Keypair,
    observer: Keypair,
}
impl Agents {
    pub fn bootstrap(gate: Key, seats: [Key; 7], max_orders: u64) -> (Self, Charter) {
        let agents = Self {
            workers: (0..3).map(|_| Worker::new()).collect(),
            issuer: keypair(),
            observer: keypair(),
        };
        let founders = std::array::from_fn(|i| agents.workers[i].identity(0));
        let charter = Charter {
            policy: measurement(),
            nonce: public(&keypair()),
            issuer: public(&agents.issuer),
            gate,
            founders,
            seats,
            lab: true,
            max_orders,
        };
        (agents, charter)
    }
    fn request(&self, s: &State, i: Id, action: Action, new: Option<&Worker>) -> Result<Request> {
        let intent = s.intent(i, action)?;
        let keys = s.keys(&intent)?;
        let msg = digest(&intent);
        let mut signatures = vec![];
        for k in keys {
            let key = self
                .workers
                .iter()
                .chain(new)
                .flat_map(|w| w.0.iter())
                .chain([&self.issuer])
                .find(|a| public(a) == k)
                .ok_or_else(|| anyhow!("not a lab credential"))?;
            signatures.push(sign(key, &msg));
        }
        let request = Request { intent, signatures };
        s.apply(&request)?; // never release a signature for a rejected effect
        Ok(request)
    }
}

#[derive(Serialize, Deserialize)]
struct Work {
    state: State,
    job: Key,
    proof: Vec<u8>,
}
#[derive(Serialize, Deserialize, PartialEq, Debug)]
struct Output {
    terms: Key,
    result: Vec<u64>,
    signature: Vec<u8>,
}

fn save(path: &Path, data: &[u8]) -> Result<()> {
    let tmp = path.with_extension("partial");
    let mut out = File::create(&tmp)?;
    out.write_all(data)?;
    out.sync_all()?;
    fs::rename(tmp, path)?;
    File::open(path.parent().unwrap())?.sync_all()?;
    Ok(())
}
fn execute(dir: &Path, gate: &Keypair, observer: Key, w: Work) -> Result<Output> {
    let s = w.state;
    ensure!(
        s.charter.gate == public(gate) && s.charter.policy == measurement(),
        "service substitution"
    );
    verify(
        &observer,
        &digest(&("LOCAL-ONLY", digest(&s), w.job)),
        &w.proof,
    )?;
    let p = s.job(w.job)?;
    ensure!((1..=32).contains(&p.values.len()), "size");
    let right = s.right(w.job)?;
    let lock = OpenOptions::new()
        .create(true)
        .truncate(false)
        .write(true)
        .open(dir.join("lock"))?;
    lock.lock_exclusive()?;
    let high = dir.join("tip");
    if high.exists() {
        let (rev, hash): (u64, Key) = bcs::from_bytes(&fs::read(&high)?)?;
        ensure!(
            s.rev > rev || (s.rev == rev && hash == digest(&s)),
            "rollback"
        );
    }
    save(&high, &bcs::to_bytes(&(s.rev, digest(&s)))?)?;
    let name = hex::encode(p.id);
    let claim = dir.join(format!("{name}.claim"));
    let result = dir.join(format!("{name}.result"));
    let terms = digest(&(
        s.charter.nonce,
        p.id,
        p.seller,
        p.buyer,
        p.claim,
        &p.values,
        SERVICE,
        9u64,
    ));
    if claim.exists() {
        ensure!(fs::read(&claim)? == terms, "conflicting reuse");
    } else {
        save(&claim, &terms)?;
    }
    let mut output = if result.exists() {
        let old: Output = bcs::from_bytes(&fs::read(&result)?)?;
        ensure!(old.terms == terms, "conflicting result");
        old
    } else {
        let mut sorted = p.values.clone();
        sorted.sort_unstable();
        Output {
            terms,
            result: sorted,
            signature: vec![],
        }
    };
    // A proof refresh can rebind an existing pure result, never create another job.
    ensure!(
        output.result.len() == p.values.len()
            && output.result.windows(2).all(|v| v[0] <= v[1])
            && p.values
                .iter()
                .all(|v| p.values.iter().filter(|x| x == &v).count()
                    == output.result.iter().filter(|x| x == &v).count()),
        "journal"
    );
    output.signature = sign(gate, &digest(&(right, &output.result)));
    save(&result, &bcs::to_bytes(&output)?)?;
    Ok(output)
}

pub fn service(dir: &Path, observer: Key) -> Result<()> {
    service_checked(dir, observer, |_| Ok(()))
}
pub fn service_checked(
    dir: &Path,
    observer: Key,
    mut check: impl FnMut(&State) -> Result<()>,
) -> Result<()> {
    let gate = keypair();
    println!("{}", hex::encode(public(&gate)));
    let mut stdin = std::io::stdin().lock();
    loop {
        let mut line = String::new();
        if stdin.by_ref().take(49152).read_line(&mut line)? == 0 {
            break;
        }
        ensure!(line.ends_with('\n'), "oversize IPC");
        let work: Work = bcs::from_bytes(&hex::decode(line.trim())?)?;
        check(&work.state)?;
        println!(
            "{}",
            hex::encode(bcs::to_bytes(&execute(dir, &gate, observer, work)?)?)
        );
    }
    Ok(())
}
struct Gate {
    child: Child,
    pipe: ChildStdin,
    reply: BufReader<ChildStdout>,
    key: Key,
}
impl Drop for Gate {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}
impl Gate {
    fn start(dir: &Path, observer: Key) -> Result<Self> {
        fs::create_dir(dir)?;
        let mut child = Command::new(std::env::current_exe()?)
            .env_clear()
            .arg("service")
            .arg(dir)
            .arg(hex::encode(observer))
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()?;
        let pipe = child.stdin.take().unwrap();
        let mut reply = BufReader::new(child.stdout.take().unwrap());
        let mut line = String::new();
        reply.read_line(&mut line)?;
        let key = hex::decode(line.trim())?
            .try_into()
            .map_err(|_| anyhow!("service bootstrap"))?;
        Ok(Self {
            child,
            pipe,
            reply,
            key,
        })
    }
    fn call(&mut self, s: &State, job: Key, observer: &Keypair) -> Result<Output> {
        let proof = sign(observer, &digest(&("LOCAL-ONLY", digest(s), job)));
        let work = Work {
            state: s.clone(),
            job,
            proof,
        };
        writeln!(self.pipe, "{}", hex::encode(bcs::to_bytes(&work)?))?;
        let mut line = String::new();
        self.reply.read_line(&mut line)?;
        Ok(bcs::from_bytes(&hex::decode(line.trim())?)?)
    }
}

fn row(s: &State, event: usize, i: Id, name: &str, mut fields: Value) -> Value {
    let map = fields.as_object_mut().unwrap();
    map.insert("event".into(), json!(event));
    map.insert("actor".into(), json!(i));
    map.insert("op".into(), json!(name));
    map.insert(
        "cash".into(),
        json!(s.accounts.iter().map(|a| a.cash).collect::<Vec<_>>()),
    );
    map.insert(
        "retained".into(),
        json!(s.accounts.iter().map(|a| a.retained).collect::<Vec<_>>()),
    );
    map.insert(
        "rotations".into(),
        json!(s
            .accounts
            .iter()
            .map(|a| a.identity.generation)
            .collect::<Vec<_>>()),
    );
    map.insert(
        "escrow".into(),
        json!(if s.pending.is_some() { 9 } else { 0 }),
    );
    map.insert(
        "remaining".into(),
        json!(s.pending.as_ref().map_or(0, |p| p.left)),
    );
    map.insert(
        "profile".into(),
        json!(if s.focus { "focus" } else { "explore" }),
    );
    fields
}
fn project(before: &State, after: &State, event: usize, r: &Request) -> Option<Value> {
    let i = r.intent.actor;
    let (name, fields) = match &r.intent.action {
        Action::Open {
            seller,
            input,
            fuel,
            ..
        } => (
            "open",
            json!({"order":after.orders,"seller":seller,"amount":9,"earned_part":after.pending.as_ref()?.earned,"values":input,"fuel":fuel}),
        ),
        Action::Rotate(_) => ("rotate", json!({})),
        Action::Spawn(_) => ("spawn", json!({"child":before.accounts.len(),"capital":12})),
        Action::Elect { seats, focus } => (
            "elect",
            json!({"seats":seats,"votes":focus.map(|f|if f{"focus"}else{"explore"})}),
        ),
        Action::Pulse { .. } | Action::Deliver { .. } => {
            let p = before.pending.as_ref()?;
            let mut x = json!({"order":p.number,"buyer":p.buyer,"seller":p.seller,"earned_part":p.earned,"amount":if after.pending.is_none(){9}else{0}});
            if let Action::Deliver { output, .. } = &r.intent.action {
                x["outcome"] = json!("settled");
                x["result"] = json!(output);
                ("deliver", x)
            } else {
                x["outcome"] = json!(if after.pending.is_none() {
                    "refunded"
                } else {
                    "pending"
                });
                ("pulse", x)
            }
        },
        _ => return None,
    };
    Some(row(after, event, i, name, fields))
}
struct Driver<F> {
    agents: Agents,
    gate: Gate,
    s: State,
    evidence: File,
    trace: File,
    count: usize,
    commit: F,
}
impl<F: FnMut(&State, &Request, &State) -> Result<()>> Driver<F> {
    fn step(&mut self, i: Id, action: Action, new: Option<&Worker>) -> Result<()> {
        let r = self.agents.request(&self.s, i, action, new)?;
        let next = self.s.apply(&r)?;
        (self.commit)(&self.s, &r, &next)?;
        let mut event = None;
        if let Some(v) = project(&self.s, &next, self.count + 1, &r) {
            self.count += 1;
            event = Some(self.count);
            writeln!(self.trace, "{v}")?;
        }
        writeln!(
            self.evidence,
            "{}",
            json!({"event":event,"revision":next.rev,"request_id":hex::encode(digest(&r.intent)),
            "request":r,"post":hex::encode(digest(&next)),"usage":next.network,"state":hex::encode(bcs::to_bytes(&next)?)})
        )?;
        self.s = next;
        Ok(())
    }
    fn order(&mut self) -> Result<()> {
        let (b, action) = self.s.purchase()?;
        self.step(b, action, None)?;
        let p = self.s.pending.clone().unwrap();
        let seller = p.seller;
        let buyer = self.s.acct(b)?;
        if buyer.buys >= 2 && buyer.identity.generation == 0 {
            let w = Worker::new();
            self.step(b, Action::Rotate(w.identity(1)), Some(&w))?;
            self.agents.workers[b as usize] = w;
        }
        if policy::available(p.number as u32 - 1, seller as u32, p.values.len() > 16) {
            self.step(seller, Action::Claim { job: p.id }, None)?;
            let o = self.gate.call(&self.s, p.id, &self.agents.observer)?;
            if p.number == 1 {
                ensure!(
                    o == self.gate.call(&self.s, p.id, &self.agents.observer)?,
                    "retry"
                );
            }
            self.step(
                seller,
                Action::Deliver {
                    job: p.id,
                    output: o.result,
                    receipt: o.signature,
                },
                None,
            )?;
        } else {
            let witness = (0..3)
                .find(|&i| i != self.s.accounts[b as usize].root && i != seller)
                .unwrap();
            for _ in 0..2 {
                self.step(b, Action::Pulse { job: p.id, witness }, None)?;
            }
        }
        let a = self.s.acct(seller)?;
        if !a.child && a.wins >= 3 && a.buys >= 1 && a.retained >= 21 && self.s.accounts.len() < 12
        {
            let w = Worker::new();
            self.step(seller, Action::Spawn(w.identity(0)), Some(&w))?;
            self.agents.workers.push(w);
        }
        if self.s.orders % 30 == 0 {
            let (seats, focus) = self.s.ballot();
            self.step(seats[0], Action::Elect { seats, focus }, None)?;
        }
        Ok(())
    }
}
pub fn run(
    dir: &Path,
    rounds: u64,
    commit: impl FnMut(&State, &Request, &State) -> Result<()>,
) -> Result<()> {
    run_with(dir, rounds, |_| Ok(()), commit)
}
pub fn run_with(
    dir: &Path,
    rounds: u64,
    init: impl FnOnce(&mut Charter) -> Result<()>,
    commit: impl FnMut(&State, &Request, &State) -> Result<()>,
) -> Result<()> {
    ensure!((1..=180).contains(&rounds), "orders");
    fs::create_dir(dir)?;
    let seats = std::array::from_fn(|_| public(&keypair()));
    let (agents, mut charter) =
        Agents::bootstrap([0; 32], seats, if rounds <= 64 { 64 } else { 2000 });
    let gate = Gate::start(&dir.join("journal"), public(&agents.observer))?;
    charter.gate = gate.key;
    init(&mut charter)?;
    let s = State::genesis(charter, false)?;
    fs::write(dir.join("genesis.json"), serde_json::to_vec_pretty(&s)?)?;
    fs::write(dir.join("genesis.pin"), hex::encode(digest(&s)))?;
    let mut trace = File::create(dir.join("trace.jsonl"))?;
    writeln!(trace, "{}", row(&s, 1, 0, "genesis", json!({})))?;
    let mut d = Driver {
        agents,
        gate,
        s,
        evidence: File::create(dir.join("requests.jsonl"))?,
        trace,
        count: 1,
        commit,
    };
    for _ in 0..rounds {
        d.order()?;
    }
    d.evidence.sync_all()?;
    d.trace.sync_all()?;
    fs::write(dir.join("final.json"), serde_json::to_vec_pretty(&d.s)?)?;
    fs::write(dir.join("final.pin"), hex::encode(digest(&d.s)))?;
    println!(
        "orders={rounds} events={} revisions={} tip={}",
        d.count,
        d.s.rev,
        hex::encode(digest(&d.s))
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn world() -> (Agents, Keypair, State) {
        let g = keypair();
        let (a, c) = Agents::bootstrap(public(&g), std::array::from_fn(|_| public(&keypair())), 64);
        (a, g, State::genesis(c, false).unwrap())
    }
    fn apply(a: &Agents, s: &State, i: Id, action: Action) -> State {
        s.apply(&a.request(s, i, action, None).unwrap()).unwrap()
    }
    fn open(a: &Agents, s: &State) -> State {
        let (i, action) = s.purchase().unwrap();
        apply(a, s, i, action)
    }
    fn forged(s: &State, i: Id, action: Action, key: &Keypair) -> Request {
        let intent = s.intent(i, action).unwrap();
        let signatures = vec![sign(key, &digest(&intent))];
        Request { intent, signatures }
    }
    fn denied(s: &State, r: &Request) {
        let before = digest(s);
        assert!(s.apply(r).is_err());
        assert_eq!(before, digest(s));
    }
    #[test]
    fn hardware_mode_refuses_lab_and_unknown_roots() {
        let (_, _, s) = world();
        assert!(State::genesis(s.charter.clone(), true).is_err());
        let mut c = s.charter.clone();
        c.lab = false;
        assert!(State::genesis(c.clone(), true).is_err());
        assert!(State::genesis(c, false).is_err());
    }
    #[test]
    fn duplicate_seats_roles_and_measurements() {
        let (_, _, s) = world();
        for n in 0..3 {
            let mut c = s.charter.clone();
            match n {
                0 => c.seats[0] = c.seats[1],
                1 => c.founders[1].roles[1] = c.founders[0].roles[0],
                _ => c.founders[0].measurement = [0; 32],
            }
            assert!(State::genesis(c, false).is_err());
        }
    }
    #[test]
    fn wealth_wrong_role_and_signature_count() {
        let (a, _, s) = world();
        let (i, x) = s.purchase().unwrap();
        for k in [
            &keypair(),
            &a.workers[0].0[1],
            &a.workers[0].0[2],
            &a.workers[1].0[0],
        ] {
            denied(&s, &forged(&s, i, x.clone(), k));
        }
        let mut r = a.request(&s, i, x, None).unwrap();
        r.signatures.push(r.signatures[0].clone());
        denied(&s, &r);
    }
    #[test]
    fn validly_signed_harmful_terms() {
        let (a, _, s) = world();
        for j in 0..4 {
            let (_, mut x) = s.purchase().unwrap();
            if let Action::Open {
                seller,
                price,
                input,
                fuel,
            } = &mut x
            {
                match j {
                    0 => *seller = 2,
                    1 => *price = 10,
                    2 => input.resize(33, u64::MAX),
                    _ => *fuel = 0,
                }
            }
            denied(&s, &forged(&s, 0, x, &a.workers[0].0[0]));
        }
    }
    #[test]
    fn copy_nonce_wrong_genesis_expiry_revocation() {
        let (a, _, s) = world();
        let (i, x) = s.purchase().unwrap();
        let r = a.request(&s, i, x.clone(), None).unwrap();
        denied(&s.apply(&r).unwrap(), &r);
        let mut foreign = s.clone();
        foreign.charter.nonce = [3; 32];
        denied(&foreign, &r);
        let revoked = apply(&a, &s, 0, Action::Revoke);
        denied(&revoked, &r);
        denied(
            &revoked,
            &forged(&revoked, 0, x.clone(), &a.workers[0].0[0]),
        );
        let mut expired = s;
        expired.accounts[0].identity.until = 0;
        denied(&expired, &forged(&expired, 0, x, &a.workers[0].0[0]));
    }
    #[test]
    fn suspend_renew_retire() {
        let (a, _, s) = world();
        let paused = apply(&a, &s, 1, Action::Suspend);
        assert!(paused.purchase().is_ok());
        assert!(a
            .request(&paused, 0, paused.purchase().unwrap().1, None)
            .is_err());
        let current = apply(&a, &paused, 1, Action::Renew { until: 8100 });
        let retired = apply(&a, &current, 1, Action::Retire);
        assert!(a
            .request(&retired, 1, Action::Renew { until: 8192 }, None)
            .is_err());
    }
    #[test]
    fn bypass_claim_duplicate_service_and_invalid_multiset() {
        let (a, g, s) = world();
        let s = open(&a, &s);
        let p = s.pending.clone().unwrap();
        let no_gate = Action::Deliver {
            job: p.id,
            output: vec![0],
            receipt: vec![],
        };
        assert!(a.request(&s, p.seller, no_gate.clone(), None).is_err());
        let claim = Action::Claim { job: p.id };
        let claimed = apply(&a, &s, p.seller, claim.clone());
        assert!(a.request(&claimed, p.seller, no_gate, None).is_err());
        assert!(a.request(&claimed, p.seller, claim, None).is_err());
        let mut altered = p.values.clone();
        altered.sort();
        altered[0] = 0;
        *altered.last_mut().unwrap() += 1;
        let receipt = sign(&g, &digest(&(claimed.right(p.id).unwrap(), &altered)));
        assert!(a
            .request(
                &claimed,
                p.seller,
                Action::Deliver {
                    job: p.id,
                    output: altered,
                    receipt
                },
                None
            )
            .is_err());
    }
    #[test]
    fn deadline_race_and_stale_proof() {
        let (a, g, s) = world();
        let s = open(&a, &s);
        let p = s.pending.clone().unwrap();
        let s = apply(&a, &s, p.seller, Action::Claim { job: p.id });
        let mut sorted = p.values.clone();
        sorted.sort();
        let receipt = sign(&g, &digest(&(s.right(p.id).unwrap(), &sorted)));
        let pay = Action::Deliver {
            job: p.id,
            output: sorted,
            receipt,
        };
        let request = a.request(&s, p.seller, pay.clone(), None).unwrap();
        let tick = Action::Pulse {
            job: p.id,
            witness: 2,
        };
        let paid = s.apply(&request).unwrap();
        denied(&paid, &request);
        assert!(a.request(&paid, 0, tick.clone(), None).is_err());
        let first = apply(&a, &s, 0, tick.clone());
        assert!(a.request(&first, p.seller, pay, None).is_err());
        let refunded = apply(&a, &first, 0, tick);
        denied(&refunded, &request);
        assert_eq!(refunded.accounts[0].cash, 300);
        assert!(refunded.pending.is_none());
    }
    #[test]
    fn state_substitution_and_relay() {
        let (a, _, s) = world();
        let relay = [5; 32];
        let before = Profile::new(relay, &s).unwrap();
        let r = a.request(&s, 0, s.purchase().unwrap().1, None).unwrap();
        let mut post = Profile::new(relay, &s.apply(&r).unwrap()).unwrap();
        let args = post.args(&r).unwrap();
        assert!(before.validate(relay, &args).is_ok());
        assert!(before.validate([6; 32], &args).is_err());
        post.cash[0] -= 1;
        post.cash[2] += 1;
        assert!(before.validate(relay, &post.args(&r).unwrap()).is_err());
    }
    #[test]
    fn quota_survives_restart_and_refunds_have_reserve() {
        let (a, _, mut s) = world();
        let x = s.purchase().unwrap().1;
        s.families[0].0[0] = 1800;
        let restored = bcs::from_bytes::<State>(&bcs::to_bytes(&s).unwrap()).unwrap();
        assert!(a.request(&restored, 0, x, None).is_err());
        s.families[0].0[0] = 1791;
        let s = open(&a, &s);
        let tick = Action::Pulse {
            job: s.pending.as_ref().unwrap().id,
            witness: 2,
        };
        let s = apply(&a, &s, 0, tick.clone());
        let s = apply(&a, &s, 0, tick);
        assert_eq!(s.families[0].0[0], 1800);
        assert_eq!(s.accounts[0].cash, 300);
    }
    #[test]
    fn journal_racing_claims_crash_and_recovery() {
        let (a, g, s) = world();
        let s = open(&a, &s);
        let job = s.pending.as_ref().unwrap().id;
        let s = apply(&a, &s, 1, Action::Claim { job });
        let d = std::env::temp_dir().join(hex::encode(job));
        fs::create_dir(&d).unwrap();
        let call = || {
            execute(
                &d,
                &g,
                public(&a.observer),
                Work {
                    state: s.clone(),
                    job,
                    proof: sign(&a.observer, &digest(&("LOCAL-ONLY", digest(&s), job))),
                },
            )
        };
        let original = std::thread::scope(|scope| {
            let other = scope.spawn(call);
            let x = call().unwrap();
            assert_eq!(x, other.join().unwrap().unwrap());
            x
        });
        let result = d.join(format!("{}.result", hex::encode(job)));
        fs::rename(&result, result.with_extension("partial")).unwrap();
        assert_eq!(call().unwrap(), original);
        fs::write(d.join(format!("{}.claim", hex::encode(job))), [0; 32]).unwrap();
        assert!(call().is_err());
        save(
            &d.join("tip"),
            &bcs::to_bytes(&(s.rev + 1, digest(&s))).unwrap(),
        )
        .unwrap();
        assert!(call().is_err());
        fs::remove_dir_all(d).unwrap();
    }
}

pub mod autonomy;
pub mod evidence;
pub mod enterprise;
pub mod exchange;
pub mod factory;

pub mod operators;
pub mod production;

pub mod evolution;
