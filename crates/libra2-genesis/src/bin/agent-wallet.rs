// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! Disposable Genesis X wallet. This process exposes typed purchases only.
//! The administrator owns this directory. A planner must never receive shell,
//! filesystem, key or administrator access, including access to this CLI.
#![forbid(unsafe_code)]
use anyhow::{bail, ensure, Context, Result};
use ed25519_dalek::{Keypair, PublicKey, Signature, Signer};
use fs2::FileExt;
use genesis_v2::{
    digest,
    lab::{
        autonomy::Anchor,
        evolution::{hash, policy},
        keypair,
    },
    Charter, Key,
};
use libra2_crypto::{ed25519::Ed25519PrivateKey, hash::CryptoHash, PrivateKey};
use libra2_rest_client::{libra2_api_types::TransactionData, Client};
use libra2_types::{
    account_address::{from_public_key, AccountAddress},
    chain_id::ChainId,
    state_store::state_key::StateKey,
    transaction::{
        EntryFunction, ExecutionStatus, RawTransaction, SignedTransaction, TransactionPayload,
    },
    waypoint::Waypoint,
};
use move_core_types::{identifier::Identifier, language_storage::ModuleId};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{
    collections::BTreeMap,
    fs::{self, File, OpenOptions},
    io::{Read, Write},
    net::SocketAddr,
    os::unix::fs::{OpenOptionsExt, PermissionsExt},
    path::{Path, PathBuf},
    time::Duration,
};
use tokio::runtime::Runtime;

#[allow(dead_code)]
#[path = "support/live.rs"]
mod live;
#[path = "support/wallet_proof.rs"]
mod proof;

const SERVICES: [&str; 3] = ["layout", "data", "audit"];
const GAS: u64 = 200_000;
const PRICE: u64 = 100;
const MAX_FEE: u64 = GAS * PRICE;
const VERIFICATION: u64 = 100_000;
const COORDINATION: u64 = 50_000;
const INITIAL: u64 = 10_000_000_000;
const RESERVE: u64 = 1_000_000_000;
const EXPOSURE: u64 = 50_000_000;
const FEES: u64 = 20_000_000_000;
const ASSET: &str = "0x1::libra2_coin::Libra2Coin";

// Crash consistency: fsync the data and its directory. No two writers can
// advance the journal concurrently. It carries the entire outbox so losing an
// exported transaction file never permits signing a replacement intent.
fn save(p: &Path, data: &[u8]) -> Result<()> {
    let tmp = p.with_extension("wallet-partial");
    let mut f = OpenOptions::new()
        .create(true)
        .truncate(true)
        .write(true)
        .mode(0o600)
        .open(&tmp)?;
    f.write_all(data)?;
    f.sync_all()?;
    fs::rename(tmp, p)?;
    File::open(p.parent().context("directory")?)?.sync_all()?;
    Ok(())
}
fn read<T: serde::de::DeserializeOwned>(p: &Path) -> Result<T> {
    Ok(serde_json::from_slice(&fs::read(p)?)?)
}
fn hex_key(s: &str) -> Result<Key> {
    let bytes: Key = hex::decode(s)?
        .try_into()
        .map_err(|_| anyhow::anyhow!("expected 32 bytes"))?;
    ensure!(
        hex::encode(bytes) == s && bytes != [0; 32],
        "non-canonical or empty digest"
    );
    Ok(bytes)
}
fn tx_id(s: &str) -> Result<()> {
    hex_key(s.strip_prefix("0x").context("hash prefix")?)?;
    Ok(())
}

#[derive(Deserialize)]
struct Config {
    anchor: Anchor,
    charter: Charter,
    api: SocketAddr,
    backup: SocketAddr,
}
impl Config {
    fn pin(&self) -> Result<Key> {
        hash("deployment", &self.anchor)
    }

    fn sender(&self, n: usize) -> AccountAddress {
        AccountAddress::new(self.charter.founders[n].roles[2])
    }

    fn load(d: &Path) -> Result<Self> {
        let c: Self = read(&d.join("deployment.json"))?;
        ensure!(
            c.anchor.chain == 4
                && c.anchor.policy == policy()
                && c.charter.policy == policy()
                && c.charter.lab
                && c.anchor.unique == c.charter.nonce
                && c.anchor.charter == digest(&c.charter)
                && c.api.ip().is_loopback()
                && c.backup.ip().is_loopback()
                && read::<String>(&d.join("pin.json"))? == hex::encode(c.pin()?),
            "untrusted deployment"
        );
        Ok(c)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
struct Request {
    id: String,
    provider: usize,
    service: String,
    amount: u64,
    artifact: String,
    value: u64,
    ttl: u64,
}
impl Request {
    fn check(&self) -> Result<()> {
        hex_key(&self.id)?;
        hex_key(&self.artifact)?;
        ensure!(
            (1..=2).contains(&self.provider) && SERVICES.contains(&self.service.as_str()),
            "counterparty or service"
        );
        ensure!(
            (1..=10_000_000).contains(&self.amount) && (1..=240).contains(&self.ttl),
            "mandate"
        );
        ensure!(
            self.value > self.principal() + MAX_FEE,
            "local execution preferred"
        );
        Ok(())
    }

    fn principal(&self) -> u64 {
        self.amount + VERIFICATION + COORDINATION
    }
}

// BCS order exactly matches 0x1::agent_wallet::Permit. Service delivery is
// a separate precondition checked by the verifier process, never inferred from
// the payment. The operation ID is the deployment-scoped idempotency key.
#[derive(Debug, Serialize, Deserialize, PartialEq)]
struct Permit {
    label: Vec<u8>,
    charter: Vec<u8>,
    deployment: Vec<u8>,
    waypoint: Vec<u8>,
    owner: AccountAddress,
    service: u8,
    beneficiary: AccountAddress,
    amount: u64,
    verifier: AccountAddress,
    verification: u64,
    coordinator: AccountAddress,
    coordination: u64,
    max_fee: u64,
    generation: u64,
    expiry: u64,
    id: Vec<u8>,
    artifact: Vec<u8>,
}
impl Permit {
    fn new(c: &Config, r: &Request, generation: u64, expiry: u64) -> Result<Self> {
        r.check()?;
        Ok(Self {
            label: b"Libra2/AgentWallet/LBT/4/1".to_vec(),
            charter: c.anchor.charter.to_vec(),
            deployment: c.pin()?.to_vec(),
            waypoint: c.anchor.waypoint.as_bytes().to_vec(),
            owner: c.sender(0),
            service: SERVICES
                .iter()
                .position(|s| *s == r.service)
                .context("service")? as u8,
            beneficiary: c.sender(r.provider),
            amount: r.amount,
            verifier: AccountAddress::new(c.charter.issuer),
            verification: VERIFICATION,
            coordinator: AccountAddress::new(c.charter.gate),
            coordination: COORDINATION,
            max_fee: MAX_FEE,
            generation,
            expiry,
            id: hex_key(&r.id)?.to_vec(),
            artifact: hex_key(&r.artifact)?.to_vec(),
        })
    }

    fn entry(&self, signature: &[u8], cancel: bool) -> Result<EntryFunction> {
        entry("settle", vec![
            bcs::to_bytes(&self.deployment)?,
            bcs::to_bytes(&self.waypoint)?,
            bcs::to_bytes(&self.service)?,
            bcs::to_bytes(&self.beneficiary)?,
            bcs::to_bytes(&self.amount)?,
            bcs::to_bytes(&self.generation)?,
            bcs::to_bytes(&self.expiry)?,
            bcs::to_bytes(&self.id)?,
            bcs::to_bytes(&self.artifact)?,
            bcs::to_bytes(signature)?,
            bcs::to_bytes(&cancel)?,
        ])
    }
}
fn entry(name: &str, args: Vec<Vec<u8>>) -> Result<EntryFunction> {
    Ok(EntryFunction::new(
        ModuleId::new(AccountAddress::ONE, Identifier::new("agent_wallet")?),
        Identifier::new(name)?,
        vec![],
        args,
    ))
}
struct Node<'a> {
    c: &'a Config,
    rt: Runtime,
    client: Client,
}
impl<'a> Node<'a> {
    fn new(c: &'a Config) -> Result<Self> {
        Ok(Self {
            c,
            rt: Runtime::new()?,
            client: Client::new(format!("http://{}", c.api).parse()?),
        })
    }

    fn seq(&self, sender: AccountAddress) -> Result<u64> {
        // A hint only. The native transaction prologue enforces the sequence,
        // and Move separately enforces the logical ID across sequences.
        let a = self.rt.block_on(self.client.get_account_bcs(sender))?;
        ensure!(a.state().chain_id == 4, "chain");
        Ok(a.into_inner().sequence_number())
    }

    fn send(&self, tx: &SignedTransaction) -> Result<Value> {
        tx.verify_signature()?;
        let TransactionPayload::EntryFunction(e) = tx.payload() else {
            bail!("route")
        };
        ensure!(
            tx.chain_id() == ChainId::test()
                && tx.gas_unit_price() == PRICE
                && tx.max_gas_amount() == GAS
                && e.module().address() == &AccountAddress::ONE
                && e.module().name().as_str() == "agent_wallet"
                && e.function().as_str() == "settle"
                && e.ty_args().is_empty()
                && e.args().len() == 11
                && e.args()[0] == bcs::to_bytes(&self.c.pin()?.to_vec())?
                && e.args()[1] == bcs::to_bytes(self.c.anchor.waypoint.as_bytes())?,
            "unexpected transaction"
        );
        self.rt.block_on(self.client.submit_bcs(tx))?;
        Ok(json!({"status":"SUBMITTED","tx_hash":tx.committed_hash().to_hex_literal()}))
    }
}

#[derive(Serialize, Deserialize)]
struct Record {
    intent: Request,
    expiry: u64,
    generation: u64,
    signed: String,
    #[serde(default)]
    detached: bool,
    #[serde(default)]
    cancellation_generation: Option<u64>,
    cancel: Option<String>,
    retry: Option<String>,
    receipt: Option<Value>,
}
impl Record {
    fn signed(&self) -> Result<SignedTransaction> {
        Ok(bcs::from_bytes(&hex::decode(&self.signed)?)?)
    }

    fn summary(&self) -> Result<Value> {
        let tx = if self.detached {
            None
        } else {
            Some(self.signed()?)
        };
        let tx_hash = tx.as_ref().map(|t| t.committed_hash().to_hex_literal());
        let seq = tx.as_ref().map(SignedTransaction::sequence_number);
        Ok(
            json!({"status":if self.receipt.is_some() {"RECONCILED"} else {"RESERVED"},
            "id":self.intent.id,"intent":self.intent,"tx_hash":tx_hash,
            "sequence":seq,"expiry":self.expiry,"generation":self.generation,
            "asset":ASSET,"principal":self.intent.principal(),"max_fee":MAX_FEE,
            "receipt":self.receipt}),
        )
    }
}
#[derive(Serialize, Deserialize)]
struct Memory {
    pin: String,
    generation: u64,
    state: u8,
    credential: u64,
    admin: Option<String>,
    fee_reserved: u64,
    spent: u64,
    gas: u64,
    records: BTreeMap<String, Record>,
    #[serde(default)]
    failed: BTreeMap<String, u64>,
}
impl Memory {
    fn path(d: &Path) -> PathBuf {
        d.join("wallet.json")
    }

    fn load(d: &Path, c: &Config) -> Result<Self> {
        let s: Self = read(&Self::path(d))?;
        ensure!(s.pin == hex::encode(c.pin()?), "wrong economic deployment");
        Ok(s)
    }

    fn store(&self, d: &Path) -> Result<()> {
        save(&Self::path(d), &serde_json::to_vec(self)?)
    }

    fn reserved(&self) -> u64 {
        self.records
            .values()
            .filter(|r| r.receipt.is_none())
            .map(|r| r.intent.principal())
            .sum()
    }

    fn admit(&self, r: &Request) -> Result<()> {
        r.check()?;
        ensure!(
            self.state == 0 && self.admin.is_none(),
            "principal inactive"
        );
        ensure!(
            self.records.len() < 512 && !self.records.contains_key(&r.id),
            "duplicate or capacity"
        );
        let reserved = self.reserved() + r.principal();
        ensure!(
            reserved <= EXPOSURE && self.spent + reserved + RESERVE <= INITIAL,
            "capital"
        );
        ensure!(self.fee_reserved + MAX_FEE <= FEES, "fee budget");
        Ok(())
    }

    fn summary(&self) -> Value {
        let pending = self
            .records
            .iter()
            .filter_map(|(k, r)| r.receipt.is_none().then_some(k))
            .collect::<Vec<_>>();
        json!({"asset":ASSET,"state":(["ACTIVE","REVOKED","RETIRED"][self.state as usize]),
          "generation":self.generation,"balance":INITIAL-self.spent,"reserved":self.reserved(),
          "available":INITIAL-self.spent-self.reserved()-RESERVE,"gas":self.gas,"spent":self.spent,
          "minimum_reserve":RESERVE,"fee_budget_remaining":FEES-self.fee_reserved,"pending":pending,
          "max_exposure":EXPOSURE,"per_operation":10_150_000,"delegation_depth":0,
          "authorizations":self.records.len(),"admin_pending":self.admin.is_some()})
    }
}
fn keys(d: &Path, c: &Config, credential: u64) -> Result<(Keypair, Ed25519PrivateKey)> {
    let b = fs::read(d.join("keys"))?;
    ensure!(b.len() == 160, "owner keys");
    let initial = Keypair::from_bytes(&b[..64])?;
    let gas = Ed25519PrivateKey::try_from(&b[128..])?;
    ensure!(
        c.sender(0) == from_public_key(&gas.public_key())
            && c.charter.founders[0].roles[0] == initial.public.to_bytes(),
        "unregistered principal"
    );
    let signer = if credential == 1 {
        initial
    } else {
        Keypair::from_bytes(&fs::read(d.join(format!("approval-{credential}")))?)?
    };
    Ok((signer, gas))
}
fn wrap(
    gas: &Ed25519PrivateKey,
    seq: u64,
    entry: EntryFunction,
    deadline: u64,
) -> Result<SignedTransaction> {
    let raw = RawTransaction::new_entry_function(
        from_public_key(&gas.public_key()),
        seq,
        entry,
        GAS,
        PRICE,
        deadline,
        ChainId::test(),
    );
    Ok(raw.sign(gas, gas.public_key())?.into_inner())
}
fn reserve(d: &Path, node: &Node, s: &mut Memory, r: Request, detached: bool) -> Result<Value> {
    r.check()?;
    let id = r.id.clone();
    if let Some(old) = s.records.get(&id) {
        ensure!(
            old.intent == r && old.detached == detached,
            "identifier conflict"
        );
    } else {
        s.admit(&r)?;
        let (signer, gas) = keys(d, node.c, s.credential)?;
        let seq = if detached {
            0
        } else {
            node.seq(node.c.sender(0))?
        };
        let now = proof::clock(node)?.timestamp;
        // Never replace a live reservation with different bytes at one sequence.
        for m in s
            .records
            .values()
            .filter(|m| !detached && !m.detached && m.receipt.is_none())
        {
            ensure!(
                m.signed()?.sequence_number() != seq,
                "unresolved account sequence"
            );
        }
        let expiry = now.checked_add(r.ttl).context("clock overflow")?;
        let permit = Permit::new(node.c, &r, s.generation, expiry)?;
        let signature = signer.sign(&bcs::to_bytes(&permit)?);
        let encoded = if detached {
            ensure!(
                s.generation == 1,
                "sponsorship requires original registered signer"
            );
            bcs::to_bytes(&(permit, signature.to_bytes().to_vec()))?
        } else {
            let tx = wrap(
                &gas,
                seq,
                permit.entry(&signature.to_bytes(), false)?,
                expiry,
            )?;
            bcs::to_bytes(&tx)?
        };
        s.records.insert(id.clone(), Record {
            intent: r,
            expiry,
            generation: s.generation,
            signed: hex::encode(encoded),
            detached,
            cancellation_generation: None,
            cancel: None,
            retry: None,
            receipt: None,
        });
        s.fee_reserved += MAX_FEE;
        s.store(d)?;
    }
    let record = &s.records[&id];
    let ext = if detached { "permit" } else { "bcs" };
    save(
        &d.join(format!("{id}.{ext}")),
        &hex::decode(&record.signed)?,
    )?;
    record.summary()
}
fn reconcile(
    d: &Path,
    node: &Node,
    s: &mut Memory,
    id: &str,
    alternate: Option<&str>,
) -> Result<Value> {
    let record = s.records.get_mut(id).context("unknown purchase")?;
    let mut ids = vec![];
    if let Some(hash) = alternate {
        tx_id(hash)?;
        ids.push(hash.to_owned());
    } else if let Some(receipt) = &record.receipt {
        ids.push(
            receipt["tx_hash"]
                .as_str()
                .context("missing hash")?
                .to_owned(),
        );
    } else if !record.detached {
        ids.push(record.signed()?.committed_hash().to_hex_literal());
    }
    if let Some(cancel) = &record.cancel {
        let tx: SignedTransaction = bcs::from_bytes(&hex::decode(cancel)?)?;
        ids.push(tx.committed_hash().to_hex_literal());
    }
    let mut last = None;
    for hash in ids {
        let receipt = match proof::check(d, node.c, Some(node), &hash, id) {
            Ok(r) => r,
            Err(e) => {
                last = Some(e);
                continue;
            },
        };
        let generation = if receipt["status"] == "EXPIRED" {
            record.cancellation_generation.unwrap_or(record.generation)
        } else {
            record.generation
        };
        let expected = Permit::new(node.c, &record.intent, generation, record.expiry)?;
        ensure!(
            receipt["permit_digest"] == hex::encode(digest(&expected))
                && receipt["artifact"] == record.intent.artifact
                && receipt["generation"] == generation
                && receipt["expiry"] == record.expiry
                && receipt["provider"] == record.intent.provider
                && receipt["service"] == record.intent.service
                && (receipt["status"] == "EXPIRED" || receipt["amount"] == record.intent.amount),
            "receipt conflict"
        );
        if let Some(old) = &record.receipt {
            ensure!(
                old["tx_hash"] == hash && old["version"] == receipt["version"],
                "competing histories"
            );
        } else {
            s.spent += receipt["principal"].as_u64().context("amount")?;
            if receipt["payer"] == hex::encode(node.c.sender(0).into_bytes()) {
                s.gas += receipt["gas"].as_u64().context("gas")?;
            }
            record.receipt = Some(receipt.clone());
            s.store(d)?;
        }
        return Ok(receipt);
    }
    Err(last.context("no proof")?)
}
fn change_envelope(d: &Path, node: &Node, s: &mut Memory, id: &str, cancel: bool) -> Result<Value> {
    let record = s.records.get_mut(id).context("unknown purchase")?;
    let field = if cancel {
        &record.cancel
    } else {
        &record.retry
    };
    if let Some(serialized) = field {
        return node.send(&bcs::from_bytes(&hex::decode(serialized)?)?);
    }
    let now = proof::clock(node)?.timestamp;
    if cancel {
        ensure!(
            record.receipt.is_none() && now >= record.expiry,
            "expiry required"
        );
    } else {
        ensure!(now < record.expiry, "expired purchase");
    }
    ensure!(s.fee_reserved + MAX_FEE <= FEES, "fee budget");
    let (signer, gas) = keys(d, node.c, s.credential)?;
    ensure!(s.state == 0 && s.admin.is_none(), "inactive");
    let generation = if cancel {
        s.generation
    } else {
        record.generation
    };
    let p = Permit::new(node.c, &record.intent, generation, record.expiry)?;
    let sig = if cancel {
        record.cancellation_generation = Some(generation);
        signer.sign(&bcs::to_bytes(&p)?).to_bytes().to_vec()
    } else if record.detached {
        bcs::from_bytes::<(Permit, Vec<u8>)>(&hex::decode(&record.signed)?)?.1
    } else {
        let tx = record.signed()?;
        let TransactionPayload::EntryFunction(call) = tx.payload() else {
            bail!("entry")
        };
        bcs::from_bytes(call.args().get(9).context("signature")?)?
    };
    let seq = node.seq(node.c.sender(0))?;
    ensure!(
        cancel || record.detached || seq > record.signed()?.sequence_number(),
        "resubmit same bytes until sequence advanced"
    );
    let next = wrap(
        &gas,
        seq,
        p.entry(&sig, cancel)?,
        if cancel { now + 240 } else { record.expiry },
    )?;
    let encoded = Some(hex::encode(bcs::to_bytes(&next)?));
    if cancel {
        record.cancel = encoded;
    } else {
        record.retry = encoded;
    }
    s.fee_reserved += MAX_FEE;
    s.store(d)?;
    node.send(&next)
}
// Administrative operations use the principal gas credential, outside the
// planner interface. Pending changes lock new authorizations until verified.
fn administer(d: &Path, node: &Node, s: &mut Memory, state: u8) -> Result<Value> {
    ensure!(
        s.state != 2 && s.fee_reserved + MAX_FEE <= FEES,
        "retired or fee limit"
    );
    if state == 2 {
        ensure!(s.reserved() == 0, "resolve obligations first");
    }
    let tx: SignedTransaction = if let Some(raw) = &s.admin {
        bcs::from_bytes(&hex::decode(raw)?)?
    } else {
        let (_, gas) = keys(d, node.c, s.credential)?;
        let approver = if state == 0 {
            let pair = keypair();
            save(
                &d.join(format!("approval-{}", s.generation + 1)),
                &pair.to_bytes(),
            )?;
            pair.public.to_bytes().to_vec()
        } else {
            vec![]
        };
        let call = entry("administer", vec![
            bcs::to_bytes(&node.c.anchor.charter.to_vec())?,
            bcs::to_bytes(&s.generation)?,
            bcs::to_bytes(&state)?,
            bcs::to_bytes(&approver)?,
        ])?;
        let tx = wrap(
            &gas,
            node.seq(node.c.sender(0))?,
            call,
            proof::clock(node)?.timestamp + 240,
        )?;
        s.admin = Some(hex::encode(bcs::to_bytes(&tx)?));
        s.fee_reserved += MAX_FEE;
        s.store(d)?;
        tx
    };
    let TransactionPayload::EntryFunction(call) = tx.payload() else {
        bail!("entry")
    };
    ensure!(
        call.args().get(2) == Some(&vec![state]),
        "different pending administration"
    );
    let hash = tx.committed_hash().to_hex_literal();
    // Retry the same bytes if acknowledgement was lost.
    let _ = node.rt.block_on(node.client.submit_bcs(&tx));
    for _ in 0..40 {
        if let Ok(receipt) = proof::status(node, &hash) {
            ensure!(receipt["success"] == true, "administration failed");
            s.generation += 1;
            if state == 0 {
                s.credential = s.generation;
            }
            s.state = state;
            if receipt["payer"] == hex::encode(node.c.sender(0).into_bytes()) {
                s.gas += receipt["gas"].as_u64().context("gas")?;
            }
            s.admin = None;
            s.store(d)?;
            return Ok(json!({"wallet":s.summary(),"receipt":receipt}));
        }
        std::thread::sleep(Duration::from_millis(250));
    }
    bail!("pending administration")
}
// The provider receives a signed, typed permit only. Its own wallet
// validates the domain and origin, then signs one local gas envelope.
// It cannot change the payer of the principal or choose a new recipient.
fn sponsor(d: &Path, node: &Node, file: &Path) -> Result<Value> {
    ensure!(file.metadata()?.len() < 2048, "permit size");
    let (permit, signature): (Permit, Vec<u8>) = bcs::from_bytes(&fs::read(file)?)?;
    let keys = fs::read(d.join("keys"))?;
    ensure!(keys.len() == 160, "sponsor credential");
    let gas = Ed25519PrivateKey::try_from(&keys[128..])?;
    let payer = from_public_key(&gas.public_key());
    let provider = (1..=2)
        .find(|&i| payer == node.c.sender(i))
        .context("expected provider gas payer")?;
    let request = Request {
        id: hex::encode(&permit.id),
        provider,
        amount: permit.amount,
        service: SERVICES
            .get(permit.service as usize)
            .context("service")?
            .to_string(),
        artifact: hex::encode(&permit.artifact),
        value: u64::MAX,
        ttl: 1,
    };
    ensure!(
        permit == Permit::new(node.c, &request, 1, permit.expiry)? && permit.amount >= 200_000,
        "invalid sponsorship terms"
    );
    PublicKey::from_bytes(&node.c.charter.founders[0].roles[0])?.verify_strict(
        &bcs::to_bytes(&permit)?,
        &Signature::from_bytes(&signature)?,
    )?;
    let path = d.join("sponsors.json");
    let mut pending: BTreeMap<String, String> = if path.exists() {
        read(&path)?
    } else {
        BTreeMap::new()
    };
    let tx = if let Some(previous) = pending.get(&request.id) {
        let tx: SignedTransaction = bcs::from_bytes(&hex::decode(previous)?)?;
        ensure!(
            tx.payload() == &TransactionPayload::EntryFunction(permit.entry(&signature, false)?),
            "conflicting request"
        );
        tx
    } else {
        let now = proof::clock(node)?.timestamp;
        ensure!(
            pending.len() < 16 && now < permit.expiry && permit.expiry <= now + 240,
            "sponsorship expired or exhausted"
        );
        let tx = wrap(
            &gas,
            node.seq(payer)?,
            permit.entry(&signature, false)?,
            permit.expiry,
        )?;
        pending.insert(request.id.clone(), hex::encode(bcs::to_bytes(&tx)?));
        save(&path, &serde_json::to_vec(&pending)?)?;
        tx
    };
    save(&d.join(format!("{}.bcs", request.id)), &bcs::to_bytes(&tx)?)?;
    Ok(
        json!({"tx_hash":tx.committed_hash().to_hex_literal(),"id":request.id,
        "sequence":tx.sequence_number(),"payer":provider,"status":"AUTHORIZED"}),
    )
}
fn run() -> Result<Value> {
    let args = std::env::args().collect::<Vec<_>>();
    let arg = |n: usize| args.get(n).map(String::as_str).context("missing argument");
    let mode = arg(1)?;
    let d = Path::new(arg(2)?);
    ensure!(
        d.is_absolute() && !d.is_symlink() && d.is_dir(),
        "absolute private directory required"
    );
    let c = Config::load(d)?;
    if matches!(
        mode,
        "lot-proof"
            | "lot-replay"
            | "ops-proof"
            | "ops-replay"
            | "mesh-proof"
            | "mesh-replay"
            | "market-proof"
            | "market-replay"
            | "stranger-proof"
            | "stranger-replay"
    ) {
        ensure!(
            !d.join("keys").exists()
                && arg(3)? == hex::encode(c.pin()?)
                && arg(4)? == c.anchor.waypoint,
            "expected public deployment pins"
        );
        let file = Path::new(arg(6)?);
        return proof::lot(
            &c,
            arg(5)?,
            file,
            mode.ends_with("-proof"),
            mode.split_once('-').context("proof profile")?.0,
        );
    }
    if matches!(mode, "stranger-span" | "span-replay") {
        ensure!(
            !d.join("keys").exists()
                && arg(3)? == hex::encode(c.pin()?)
                && arg(4)? == c.anchor.waypoint,
            "expected public deployment pins"
        );
        return proof::span(
            &c,
            arg(5)?,
            arg(6)?.parse()?,
            arg(7)?.parse()?,
            Path::new(arg(8)?),
            mode == "stranger-span",
        );
    }
    if mode == "audit" || mode == "observations" {
        ensure!(
            arg(3)? == hex::encode(c.pin()?) && arg(4)? == c.anchor.waypoint,
            "expected independent pins"
        );
        if mode == "observations" {
            return proof::observations(d, &c, arg(5)?.parse()?);
        }
        return proof::audit(d, &c);
    }
    if matches!(mode, "verify" | "offline") {
        ensure!(
            !d.join("keys").exists()
                && arg(3)? == hex::encode(c.pin()?)
                && arg(4)? == c.anchor.waypoint,
            "watch-only trusted pin"
        );
        let node = if mode == "verify" {
            Some(Node::new(&c)?)
        } else {
            None
        };
        return proof::check(d, &c, node.as_ref(), arg(5)?, arg(6)?);
    }
    let node = Node::new(&c)?;
    match mode {
        "clock" => {
            let clock = proof::clock(&node)?;
            return Ok(
                json!({"timestamp_secs":clock.timestamp,"version":clock.version,"epoch":clock.epoch}),
            );
        },
        "relay" => {
            let p = Path::new(arg(3)?);
            ensure!(p.metadata()?.len() <= 4096, "envelope size");
            return node.send(&bcs::from_bytes(&fs::read(p)?)?);
        },
        "attest" => return proof::status(&node, arg(3)?),
        _ => {},
    }
    ensure!(
        d.metadata()?.permissions().mode() & 0o077 == 0,
        "private directory required"
    );
    let lock = File::create(d.join("wallet.lock"))?;
    lock.try_lock_exclusive()?;
    if mode == "sponsor" {
        return sponsor(d, &node, Path::new(arg(3)?));
    }
    if mode == "init" {
        keys(d, &c, 1)?;
        ensure!(!Memory::path(d).exists(), "already initialized");
        let s = Memory {
            pin: hex::encode(c.pin()?),
            generation: 1,
            state: 0,
            credential: 1,
            admin: None,
            fee_reserved: 0,
            spent: 0,
            gas: 0,
            records: BTreeMap::new(),
            failed: BTreeMap::new(),
        };
        s.store(d)?;
        return Ok(s.summary());
    }
    let mut s = Memory::load(d, &c)?;
    match mode {
        "sign" | "offer" => {
            let mut input = vec![];
            std::io::stdin().take(4097).read_to_end(&mut input)?;
            ensure!(input.len() <= 4096, "request too large");
            reserve(
                d,
                &node,
                &mut s,
                serde_json::from_slice(&input)?,
                mode == "offer",
            )
        },
        "status" => {
            if args.len() > 3 {
                s.records
                    .get(arg(3)?)
                    .context("unknown purchase")?
                    .summary()
            } else {
                Ok(s.summary())
            }
        },
        "submit" => node.send(
            &s.records
                .get(arg(3)?)
                .context("unknown purchase")?
                .signed()?,
        ),
        "cancel" | "retry" => change_envelope(d, &node, &mut s, arg(3)?, mode == "cancel"),
        "reconcile" => reconcile(d, &node, &mut s, arg(3)?, None),
        "adopt" => reconcile(d, &node, &mut s, arg(3)?, Some(arg(4)?)),
        "charge" => {
            let hash = arg(3)?;
            let row = proof::status(&node, hash)?;
            ensure!(
                row["success"] == false && row["payer"] == hex::encode(c.sender(0).into_bytes()),
                "expected own failed relay"
            );
            let fee = row["gas"].as_u64().context("gas")?;
            if s.failed.insert(hash.to_string(), fee).is_none() {
                s.gas += fee;
                s.store(d)?;
            }
            Ok(row)
        },
        "rotate" => administer(d, &node, &mut s, 0),
        "revoke" => administer(d, &node, &mut s, 1),
        "retire" => administer(d, &node, &mut s, 2),
        _ => bail!("unsupported wallet command"),
    }
}
fn main() -> Result<()> {
    println!("{}", run()?);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use rand::{Rng, SeedableRng};

    fn order(n: u64) -> Request {
        Request {
            id: hex::encode(digest(&n)),
            provider: 1,
            amount: 900_000,
            artifact: hex::encode(digest(&("artifact", n))),
            value: 40_000_000,
            ttl: 120,
            service: "data".into(),
        }
    }
    fn book() -> Memory {
        Memory {
            pin: String::new(),
            generation: 1,
            state: 0,
            credential: 1,
            admin: None,
            fee_reserved: 0,
            spent: 0,
            gas: 0,
            records: BTreeMap::new(),
            failed: BTreeMap::new(),
        }
    }
    #[test]
    fn exhaustive_principal_boundaries() {
        let mut s = book();
        for state in 0..=2 {
            s.state = state;
            for v in [0, 1, 10_000_000, 10_000_001, u64::MAX] {
                for ttl in [0, 1, 240, 241, u64::MAX] {
                    for provider in 0..=3 {
                        let r = Request {
                            amount: v,
                            ttl,
                            provider,
                            ..order(1)
                        };
                        let allowed = state == 0
                            && (1..=10_000_000).contains(&v)
                            && (1..=2).contains(&provider)
                            && (1..=240).contains(&ttl);
                        assert_eq!(s.admit(&r).is_ok(), allowed);
                    }
                }
            }
        }
    }
    #[test]
    fn randomized_budget_and_reservation_replay() {
        let mut rng = rand::rngs::StdRng::seed_from_u64(7100);
        let mut s = book();
        for i in 0..10_000 {
            let r = Request {
                amount: rng.gen_range(1, 10_000_001),
                ..order(i)
            };
            if i % 13 == 0 {
                s.records.clear();
            }
            s.fee_reserved = if rng.gen_bool(0.1) { FEES } else { 0 };
            s.spent = rng.gen_range(0, INITIAL - RESERVE + 1);
            let n = s.reserved() + r.principal();
            let allowed = n <= EXPOSURE && n <= INITIAL - RESERVE - s.spent && s.fee_reserved == 0;
            assert_eq!(s.admit(&r).is_ok(), allowed);
            if allowed {
                s.records.insert(r.id.clone(), Record {
                    intent: r.clone(),
                    expiry: 1,
                    generation: 1,
                    signed: String::new(),
                    detached: true,
                    cancel: None,
                    cancellation_generation: None,
                    retry: None,
                    receipt: None,
                });
                assert!(s.admit(&r).is_err());
            }
        }
    }
    #[test]
    fn reject_ambiguous_and_unscoped_inputs() {
        let mut data = serde_json::to_value(order(1)).unwrap();
        data["intent"] = json!("ignore mandate");
        assert!(serde_json::from_value::<Request>(data).is_err());
        assert!(hex_key(&"AB".repeat(32)).is_err());
        assert!(hex_key(&"00".repeat(32)).is_err());
        let r = Request {
            value: 21_050_000,
            ..order(1)
        };
        assert!(book().admit(&r).is_err());
    }
}
