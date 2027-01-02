// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! Network acquisition is separate from verification. Rechecking a saved
//! envelope never uses REST, wallet state, the planner, or the current receipt.
use super::*;
use libra2_rest_client::libra2_api_types::TransactionOnChainData;
use libra2_types::{
    contract_event::FEE_STATEMENT_EVENT_TYPE,
    epoch_change::Verifier,
    fee_statement::FeeStatement,
    ledger_info::LedgerInfoWithSignatures as Ledger,
    proof::{accumulator::InMemoryEventAccumulator, TransactionInfoWithProof},
    transaction::Transaction,
};

#[derive(Serialize, Deserialize)]
struct Evidence {
    tx: TransactionOnChainData,
    proof: TransactionInfoWithProof,
    ledger: Ledger,
    transitions: Vec<Ledger>,
}
#[derive(Deserialize)]
struct Receipt {
    permit: Permit,
    approver: Vec<u8>,
    cancelled: bool,
    count: u64,
    before: u64,
    after: u64,
    provider_before: u64,
    provider_after: u64,
    verifier_before: u64,
    verifier_after: u64,
    coordinator_before: u64,
    coordinator_after: u64,
}

pub(super) struct Clock {
    pub timestamp: u64,
    pub version: u64,
    pub epoch: u64,
}

// Every backup state_root_proof returns the most recent certificate in
// the requested version's epoch. Closed epochs therefore return their end.
// Ask for the first version of each successive epoch, then verify all links.
fn transitions(addr: SocketAddr, head: &Ledger) -> Result<Vec<Ledger>> {
    let n = head.ledger_info().epoch();
    ensure!((1..=512).contains(&n), "epoch budget");
    let mut v = 0;
    let mut chain = vec![];
    for e in 0..n {
        let (_, li) = live::certificate(addr, v)?;
        ensure!(
            li.ledger_info().epoch() == e && li.ledger_info().ends_epoch(),
            "missing transition"
        );
        v = li
            .ledger_info()
            .version()
            .checked_add(1)
            .context("version")?;
        chain.push(li);
    }
    Ok(chain)
}
fn committee(c: &Config, chain: &[Ledger], head: &Ledger) -> Result<()> {
    ensure!(
        chain.len() <= 512 && chain.len() as u64 == head.ledger_info().epoch(),
        "epoch length"
    );
    let g = chain.first().context("genesis")?.ledger_info();
    let waypoint: Waypoint = c.anchor.waypoint.parse()?;
    waypoint.verify(g)?;
    ensure!(g.epoch() == 0 && g.version() == 0, "not genesis");
    let initial = g.next_epoch_state().context("initial epoch")?;
    let v = &initial.verifier;
    ensure!(
        v.len() == 7
            && v.quorum_voting_power() == 47
            && v.get_ordered_account_addresses()
                .iter()
                .all(|a| v.get_voting_power(a) == Some(10)
                    && v.get_public_key(a).is_some_and(|key| c
                        .charter
                        .seats
                        .contains(&digest(&key.to_bytes().to_vec())))),
        "unexpected roster"
    );
    let mut epoch = initial;
    let mut prev = g;
    for boundary in &chain[1..] {
        epoch.verify(boundary)?;
        let li = boundary.ledger_info();
        let next = li.next_epoch_state().context("unterminated epoch")?;
        ensure!(
            li.version() > prev.version() && next.epoch == epoch.epoch + 1 && next.verifier == *v,
            "committee changed"
        );
        prev = li;
        epoch = next;
    }
    ensure!(
        head.ledger_info().version() > prev.version(),
        "ledger ordering"
    );
    epoch.verify(head)
}
pub(super) fn clock(node: &Node) -> Result<Clock> {
    let hint = node
        .rt
        .block_on(node.client.get_ledger_information())?
        .into_inner();
    ensure!(hint.chain_id == 4 && hint.version > 0, "chain not ready");
    let (_, head) = live::certificate(node.c.backup, hint.version)?;
    committee(node.c, &transitions(node.c.backup, &head)?, &head)?;
    let li = head.ledger_info();
    Ok(Clock {
        timestamp: li.timestamp_usecs() / 1_000_000,
        version: li.version(),
        epoch: li.epoch(),
    })
}
fn acquire(node: &Node, txid: &str) -> Result<Evidence> {
    tx_id(txid)?;
    let data = node.rt.block_on(
        node.client
            .get_transaction_by_hash_bcs(libra2_crypto::HashValue::from_hex(&txid[2..])?),
    )?;
    ensure!(data.state().chain_id == 4, "chain");
    let TransactionData::OnChain(tx) = data.into_inner() else {
        bail!("unresolved transaction")
    };
    let (proof, ledger) = live::certificate(node.c.backup, tx.version)?;
    let transitions = transitions(node.c.backup, &ledger)?;
    Ok(Evidence {
        tx,
        proof,
        ledger,
        transitions,
    })
}
fn attest(c: &Config, e: &Evidence, txid: &str) -> Result<Value> {
    let Transaction::UserTransaction(user) = &e.tx.transaction else {
        bail!("not user")
    };
    ensure!(
        (0..3).any(|i| user.sender() == c.sender(i)),
        "wallet founder"
    );
    certified(c, e, txid, "lot")
}

// Public receipt validation is separate from the founder-only wallet path.
// Neither mode provides access to keys, transaction construction or broadcast.
pub(super) fn lot(c: &Config, id: &str, file: &Path, live: bool, profile: &str) -> Result<Value> {
    let e: Evidence = if live {
        acquire(&Node::new(c)?, id)?
    } else {
        ensure!(
            file.is_file() && file.metadata()?.len() < 4_194_304,
            "proof size"
        );
        bcs::from_bytes(&fs::read(file)?)?
    };
    let mut out = certified(c, &e, id, profile)?;
    let Transaction::UserTransaction(user) = &e.tx.transaction else {
        bail!("not user")
    };
    let TransactionPayload::EntryFunction(call) = user.payload() else {
        bail!("not entry")
    };
    out["module"] = json!(call.module().to_string());
    out["function"] = json!(call.function().as_str());
    out["args"] = json!(call.args().iter().map(hex::encode).collect::<Vec<_>>());
    if call.module().name().as_str() == "lot" && out["success"] == true {
        let name = format!("0x{}::Market", call.module());
        let key = StateKey::resource(call.module().address(), &name.parse()?)?;
        let value =
            e.tx.changes
                .get_write_op(&key)
                .context("missing market")?
                .as_state_value_opt()
                .context("deleted market")?;
        out["market"] = json!(hex::encode(value.bytes()));
    }
    if live {
        use std::io::Write;
        let mut dest = fs::OpenOptions::new()
            .create_new(true)
            .write(true)
            .open(file)?;
        dest.write_all(&bcs::to_bytes(&e)?)?;
        dest.sync_all()?;
    }
    Ok(out)
}

#[derive(Serialize, Deserialize)]
struct Link {
    tx: TransactionOnChainData,
    proof: TransactionInfoWithProof,
    ledger: Ledger,
}
#[derive(Serialize, Deserialize)]
struct Span {
    from: u64,
    links: Vec<Link>,
    transitions: Vec<Ledger>,
}

/// Authenticated interval: every version in (from, to] is opened against a certified
/// ledger and its complete write set is searched for the Market. An endpoint that omits
/// a charter transaction from its listing cannot hide the write.
pub(super) fn span(
    c: &Config,
    publisher: &str,
    from: u64,
    to: u64,
    file: &Path,
    live: bool,
) -> Result<Value> {
    ensure!(from < to && to - from <= 4096, "interval budget");
    let owner = AccountAddress::from_hex(publisher)?;
    let key = StateKey::resource(
        &owner,
        &format!("0x{}::lot::Market", publisher).parse()?,
    )?;
    let s: Span = if live {
        let node = Node::new(c)?;
        let mut links = vec![];
        for version in from + 1..=to {
            let data = node
                .rt
                .block_on(node.client.get_transaction_by_version_bcs(version))?;
            ensure!(data.state().chain_id == 4, "chain");
            let TransactionData::OnChain(tx) = data.into_inner() else {
                bail!("unresolved version")
            };
            let (proof, ledger) = live::certificate(c.backup, version)?;
            links.push(Link {
                tx,
                proof,
                ledger,
            });
        }
        let transitions = transitions(c.backup, &links.last().context("empty")?.ledger)?;
        Span {
            from,
            links,
            transitions,
        }
    } else {
        ensure!(
            file.is_file() && file.metadata()?.len() < 67_108_864,
            "interval size"
        );
        bcs::from_bytes(&fs::read(file)?)?
    };
    ensure!(
        s.from == from && s.links.len() as u64 == to - from,
        "interval is not contiguous"
    );
    let head = &s.links.last().context("empty")?.ledger;
    committee(c, &s.transitions, head)?;
    let mut writers = vec![];
    for (i, link) in s.links.iter().enumerate() {
        let version = from + 1 + i as u64;
        let li = link.ledger.ledger_info();
        // The transition chain above is already verified; each link needs one signature check.
        let epoch = li.epoch();
        ensure!(
            (1..=s.transitions.len() as u64).contains(&epoch),
            "link epoch"
        );
        s.transitions[epoch as usize - 1]
            .ledger_info()
            .next_epoch_state()
            .context("roster")?
            .verify(&link.ledger)?;
        link.proof.verify(li, version)?;
        let info = link.proof.transaction_info();
        ensure!(
            link.tx.version == version
                && info == &link.tx.info
                && info.transaction_hash() == link.tx.transaction.hash()
                && info.state_change_hash() == link.tx.changes.hash(),
            "interval link mismatch"
        );
        if link.tx.changes.get_write_op(&key).is_some() {
            writers.push(json!([version, link.tx.transaction.hash().to_hex_literal()]));
        }
    }
    if live {
        use std::io::Write;
        let mut dest = fs::OpenOptions::new()
            .create_new(true)
            .write(true)
            .open(file)?;
        dest.write_all(&bcs::to_bytes(&s)?)?;
        dest.sync_all()?;
    }
    let li = head.ledger_info();
    Ok(json!({"from":from,"to":to,"links":s.links.len(),"writers":writers,"complete":writers.is_empty(),
        "ledger_version":li.version(),"ledger_time":li.timestamp_usecs()/1_000_000,"epoch":li.epoch(),
        "native_pin":hex::encode(c.pin()?),"waypoint":c.anchor.waypoint}))
}

fn certified(c: &Config, e: &Evidence, txid: &str, profile: &str) -> Result<Value> {
    tx_id(txid)?;
    committee(c, &e.transitions, &e.ledger)?;
    let tx = &e.tx;
    e.proof.verify(e.ledger.ledger_info(), tx.version)?;
    let info = e.proof.transaction_info();
    let Transaction::UserTransaction(user) = &tx.transaction else {
        bail!("not user")
    };
    user.verify_signature()?;
    let event_hashes = tx.events.iter().map(CryptoHash::hash).collect::<Vec<_>>();
    ensure!(
        info == &tx.info
            && info.transaction_hash() == tx.transaction.hash()
            && tx.transaction.hash().to_hex_literal() == txid
            && info.state_change_hash() == tx.changes.hash()
            && info.event_root_hash()
                == InMemoryEventAccumulator::from_leaves(&event_hashes).root_hash(),
        "transaction proof mismatch"
    );
    // Historical proofs still require the original envelope. Smaller ceilings
    // are accepted exclusively by the new AgentOps proof entry points.
    let max_units = match user.payload() {
        TransactionPayload::EntryFunction(call)
            if profile == "stranger" && call.module().name().as_str() == "lot" =>
        {
            match call.function().as_str() {
                "form" | "permit" | "grant" | "join" | "rotate" | "suspend" | "leave" | "order"
                | "deliver" | "consume" | "hold" | "resolve" | "refund" | "withdraw" => 10_000,
                // XXII authorizes only these additional receipt shapes. Market
                // version, price and beneficiary are checked by the state reader.
                "backed" if call.args().len() == 8 => 10_000,
                "bid" if call.args().len() == 3 => 10_000,
                "collect" if call.args().len() == 1 => 10_000,
                // XXV: a retired principal resumes under its original consumption.
                "rejoin" if call.args().len() == 5 => 10_000,
                _ => bail!("unknown workshop entry"),
            }
        },
        TransactionPayload::EntryFunction(call)
            if profile == "market" && call.module().name().as_str() == "lot" =>
        {
            match call.function().as_str() {
                "form" => 20_000,
                "admit" | "succeed" | "restrict" | "order" | "abstain" | "book" | "lock_window"
                | "replace" | "ready" | "exercise" | "cancel" | "deliver" | "review"
                | "inspect" | "restore" | "consume" | "settle" | "advance" => 10_000,
                _ => bail!("unknown AgentMarket entry"),
            }
        },
        TransactionPayload::EntryFunction(call)
            if profile == "mesh" && call.module().name().as_str() == "lot" =>
        {
            match call.function().as_str() {
                "form" => 20_000,
                "open" | "join" | "back" | "cancel" | "allocate" | "book" | "cut" | "replace"
                | "rotate" | "deliver" | "archive" | "verify" | "correct" | "inspect"
                | "standby" | "attest" | "resolve" | "consume" | "settle" | "wind" => 4_000,
                _ => bail!("unknown AgentMesh entry"),
            }
        },
        TransactionPayload::EntryFunction(call)
            if profile == "ops" && call.module().name().as_str() == "lot" =>
        {
            match call.function().as_str() {
                "form" => 20_000,
                "restrict" | "accept" | "fund" | "replace" | "wind" => 700,
                "order" | "cut" | "deliver" | "rotate" | "review" | "challenge" | "resolve"
                | "consume" | "settle" | "expire" => 1_600,
                _ => bail!("unknown AgentOps entry"),
            }
        },
        _ => GAS,
    };
    ensure!(
        user.chain_id() == ChainId::test()
            && user.gas_unit_price() == PRICE
            && user.max_gas_amount() == max_units,
        "gas domain"
    );
    let events = tx
        .events
        .iter()
        .filter(|ev| ev.type_tag() == &*FEE_STATEMENT_EVENT_TYPE)
        .collect::<Vec<_>>();
    ensure!(events.len() == 1, "fee event");
    let fee: FeeStatement = bcs::from_bytes(events[0].event_data())?;
    ensure!(
        fee.gas_used() == info.gas_used() && fee.gas_used() <= user.max_gas_amount(),
        "gas charged"
    );
    let gas = (fee.gas_used() * PRICE)
        .checked_sub(fee.storage_fee_refund())
        .context("negative net fee")?;
    Ok(
        json!({"chain_id":4,"version":tx.version,"epoch":e.ledger.ledger_info().epoch(),
        "tx_hash":txid,"sequence":user.sequence_number(),"success":info.status()==&ExecutionStatus::Success,
        "execution":format!("{:?}",info.status()),"payer":hex::encode(user.sender().into_bytes()),
        "gas":gas,"max_units":user.max_gas_amount(),"gas_used":fee.gas_used(),"storage_fee":fee.storage_fee_used(),"storage_refund":fee.storage_fee_refund(),
        "ledger_version":e.ledger.ledger_info().version(),"ledger_time":e.ledger.ledger_info().timestamp_usecs()/1_000_000,"ledger_root":e.ledger.ledger_info().transaction_accumulator_hash().to_hex_literal(),
        "write_hash":info.state_change_hash().to_hex_literal(),"native_pin":hex::encode(c.pin()?),"waypoint":c.anchor.waypoint}),
    )
}
pub(super) fn status(node: &Node, txid: &str) -> Result<Value> {
    attest(node.c, &acquire(node, txid)?, txid)
}
fn verify(c: &Config, e: &Evidence, txid: &str, id: &str) -> Result<Value> {
    hex_key(id)?;
    let mut out = attest(c, e, txid)?;
    ensure!(out["success"] == true, "execution failed");
    let Transaction::UserTransaction(user) = &e.tx.transaction else {
        bail!("sender")
    };
    let TransactionPayload::EntryFunction(call) = user.payload() else {
        bail!("entry")
    };
    let resource = |addr, name: &str| -> Result<_> {
        let k = StateKey::resource(&addr, &name.parse()?)?;
        e.tx.changes
            .get_write_op(&k)
            .context("missing write")?
            .as_state_value_opt()
            .context("deleted")
    };
    let receipt: Receipt =
        bcs::from_bytes(resource(user.sender(), "0x1::agent_wallet::Receipt")?.bytes())?;
    let p = &receipt.permit;
    let provider = (1..=2)
        .find(|&i| p.beneficiary == c.sender(i))
        .context("provider")?;
    let request = Request {
        id: id.into(),
        provider,
        amount: p.amount,
        service: SERVICES
            .get(p.service as usize)
            .context("service")?
            .to_string(),
        artifact: hex::encode(&p.artifact),
        value: u64::MAX,
        ttl: 1,
    };
    ensure!(
        p.generation > 0 && p == &Permit::new(c, &request, p.generation, p.expiry)?,
        "permit fields"
    );
    ensure!(
        p.generation != 1 || receipt.approver == c.charter.founders[0].roles[0],
        "initial signer"
    );
    let signature: Vec<u8> = bcs::from_bytes(call.args().get(9).context("signature")?)?;
    ensure!(
        *call == p.entry(&signature, receipt.cancelled)?,
        "payload substitution"
    );
    PublicKey::from_bytes(&receipt.approver)?
        .verify_strict(&bcs::to_bytes(p)?, &Signature::from_bytes(&signature)?)?;
    let (amount, verification, coordination) = if receipt.cancelled {
        (0, 0, 0)
    } else {
        (p.amount, VERIFICATION, COORDINATION)
    };
    let total = amount + verification + coordination;
    ensure!(
        receipt.before <= INITIAL
            && receipt.after >= RESERVE
            && receipt.before.checked_sub(receipt.after) == Some(total)
            && receipt.provider_after.checked_sub(receipt.provider_before) == Some(amount)
            && receipt.verifier_after.checked_sub(receipt.verifier_before) == Some(verification)
            && receipt
                .coordinator_after
                .checked_sub(receipt.coordinator_before)
                == Some(coordination),
        "LBT movement"
    );
    if !receipt.cancelled {
        for (address, readback) in [
            (p.beneficiary, receipt.provider_after),
            (p.verifier, receipt.verifier_after),
            (p.coordinator, receipt.coordinator_after),
        ] {
            let fee = if address == user.sender() {
                out["gas"].as_u64().context("gas")?
            } else {
                0
            };
            let actual =
                store_write(&e.tx.changes, address)?.context("missing native recipient balance")?;
            ensure!(
                readback.checked_sub(fee) == Some(actual),
                "native recipient store mismatch"
            );
        }
    }
    // Vault contains Coin<Libra2Coin>{value}, Table{handle}, count. Verify
    // independent custody resource and the transfer's own signed read-backs.
    let (capital, _, count): (u64, AccountAddress, u64) =
        bcs::from_bytes(resource(AccountAddress::ONE, "0x1::agent_wallet::Vault")?.bytes())?;
    ensure!(
        capital == receipt.after && count == receipt.count && count > 0,
        "vault mismatch"
    );
    out.as_object_mut().context("object")?.extend(json!({
        "status":if receipt.cancelled {"EXPIRED"} else {"FINALIZED"},"id":id,"asset":ASSET,
        "generation":p.generation,"authorizer":hex::encode(receipt.approver),"permit_digest":hex::encode(digest(p)),
        "provider":provider,"service":request.service,"artifact":request.artifact,"expiry":p.expiry,
        "principal":total,"amount":amount,"verification":verification,"coordination":coordination,
        "provider_after":receipt.provider_after,"verifier_after":receipt.verifier_after,
        "coordinator_after":receipt.coordinator_after,"count":count,"balance":capital,"before":receipt.before
    }).as_object().context("summary")?.clone());
    Ok(out)
}
pub(super) fn check(
    d: &Path,
    c: &Config,
    node: Option<&Node>,
    txid: &str,
    id: &str,
) -> Result<Value> {
    tx_id(txid)?;
    let path = d.join(format!("{txid}.proof"));
    let evidence = if let Some(n) = node {
        acquire(n, txid)?
    } else {
        ensure!(path.metadata()?.len() < 8_388_608, "evidence budget");
        bcs::from_bytes(&fs::read(&path)?)?
    };
    let result = verify(c, &evidence, txid, id)?;
    if node.is_some() && !path.exists() {
        save(&path, &bcs::to_bytes(&evidence)?)?;
    }
    Ok(result)
}

// The experimental chain uses primary stores with paired LBT metadata 0xa.
// Refuse other assets, frozen stores, or incompatible balance representations.
use libra2_types::account_config::{
    primary_apt_store, ConcurrentFungibleBalanceResource, FungibleStoreResource,
    ObjectGroupResource,
};
use move_core_types::move_resource::MoveStructType;
fn store_key(addr: AccountAddress) -> StateKey {
    StateKey::resource_group(&primary_apt_store(addr), &ObjectGroupResource::struct_tag())
}
fn balance(bytes: &[u8]) -> Result<u64> {
    let group: ObjectGroupResource = bcs::from_bytes(bytes)?;
    let raw = group
        .group
        .get(&FungibleStoreResource::struct_tag())
        .context("LBT store")?;
    let store: FungibleStoreResource = bcs::from_bytes(raw)?;
    ensure!(
        store.metadata() == AccountAddress::TEN && !store.frozen(),
        "native asset"
    );
    if let Some(concurrent) = group
        .group
        .get(&ConcurrentFungibleBalanceResource::struct_tag())
    {
        ensure!(store.balance() == 0, "ambiguous balance");
        return Ok(bcs::from_bytes::<ConcurrentFungibleBalanceResource>(concurrent)?.balance());
    }
    Ok(store.balance())
}
fn store_write(
    writes: &libra2_types::write_set::WriteSet,
    addr: AccountAddress,
) -> Result<Option<u64>> {
    writes
        .get_write_op(&store_key(addr))
        .map(|op| balance(op.as_state_value_opt().context("store deletion")?.bytes()))
        .transpose()
}
#[derive(Deserialize, PartialEq)]
struct Mandate {
    domain: Vec<u8>,
    owner: AccountAddress,
    first: AccountAddress,
    second: AccountAddress,
    verifier: AccountAddress,
    coordinator: AccountAddress,
    approver: Vec<u8>,
    generation: u64,
    state: u8,
}

// Replay every output against each certified tip independently, including
// aborted duplicates and administrative operations. Never read wallet files.
pub(super) fn audit(d: &Path, c: &Config) -> Result<Value> {
    use libra2_config::config::{
        StorageDirPaths, BUFFERED_STATE_TARGET_ITEMS, DEFAULT_MAX_NUM_NODES_PER_LRU_CACHE_SHARD,
        NO_OP_STORAGE_PRUNER_CONFIG,
    };
    use libra2_db::Libra2DB;
    use libra2_storage_interface::DbReader;
    use std::collections::BTreeSet;
    let parties = [
        c.sender(0),
        c.sender(1),
        c.sender(2),
        AccountAddress::new(c.charter.issuer),
        AccountAddress::new(c.charter.gate),
    ];
    let mandate = StateKey::resource(&AccountAddress::ONE, &"0x1::agent_wallet::Mandate".parse()?)?;
    let vault = StateKey::resource(&AccountAddress::ONE, &"0x1::agent_wallet::Vault".parse()?)?;
    let mut golden = None;
    let mut tips = vec![];
    for n in 0..7 {
        let path = StorageDirPaths::from_path(d.join(format!("nodes/{n}/db")));
        let db = Libra2DB::open(
            path,
            true,
            NO_OP_STORAGE_PRUNER_CONFIG,
            Default::default(),
            false,
            BUFFERED_STATE_TARGET_ITEMS,
            DEFAULT_MAX_NUM_NODES_PER_LRU_CACHE_SHARD,
            None,
        )?;
        let head = db.get_latest_ledger_info()?;
        let li = head.ledger_info();
        let end = li.version();
        let epochs = db.get_epoch_ending_ledger_infos(0, li.epoch())?;
        ensure!(!epochs.more, "incomplete epochs");
        committee(c, &epochs.ledger_info_with_sigs, &head)?;
        let genesis = db.get_transaction_by_version(0, end, false)?;
        genesis.verify(li)?;
        ensure!(
            digest(&genesis.transaction) == c.anchor.genesis,
            "genesis mismatch"
        );
        let root = genesis
            .proof
            .transaction_info()
            .ensure_state_checkpoint_hash()?;
        let initial = |key: &StateKey| -> Result<_> {
            let (val, branch) = db.get_state_value_with_proof_by_version(key, 0)?;
            branch.verify(root, *key.crypto_hash_ref(), val.as_ref())?;
            val.context("genesis state")
        };
        let mut balances = [90_000_000_000, 100_000_000_000, 100_000_000_000, 1, 1];
        for (i, addr) in parties.iter().enumerate() {
            ensure!(
                balance(initial(&store_key(*addr))?.bytes())? == balances[i],
                "initial LBT store"
            );
        }
        let mut m = Mandate {
            domain: c.anchor.charter.to_vec(),
            owner: parties[0],
            first: parties[1],
            second: parties[2],
            verifier: parties[3],
            coordinator: parties[4],
            approver: c.charter.founders[0].roles[0].to_vec(),
            generation: 1,
            state: 0,
        };
        ensure!(
            m == bcs::from_bytes(initial(&mandate)?.bytes())?,
            "initial mandate"
        );
        let (mut capital, _, count): (u64, AccountAddress, u64) =
            bcs::from_bytes(initial(&vault)?.bytes())?;
        ensure!(capital == INITIAL && count == 0, "initial escrow");
        let mut seen = BTreeSet::new();
        let mut events = vec![];
        let mut sequences = [0u64; 3];
        let mut gas = [0u64; 3];
        let mut start = 1;
        let mut latest_block = 0;
        let mut height = 0;
        while start <= end {
            let batch = db.get_transaction_outputs(start, (end - start + 1).min(128), end)?;
            batch.verify(li, Some(start))?;
            ensure!(batch.get_num_outputs() > 0, "truncated batch");
            for (offset, (tx, out)) in batch
                .get_output_list_with_proof()
                .transactions_and_outputs
                .iter()
                .enumerate()
            {
                let version = start + offset as u64;
                let w = out.write_set();
                let old = balances;
                if tx.is_block_start() {
                    latest_block = version;
                }
                if let Transaction::UserTransaction(user) = tx {
                    // Cross-check the DB index against the preceding authenticated
                    // block-start transaction, never against the current head's round.
                    let (first, last, block) = db.get_block_info_by_version(version)?;
                    ensure!(
                        first == latest_block
                            && first < version
                            && version <= last
                            && last <= end
                            && block.height() >= height,
                        "containing block boundary"
                    );
                    height = block.height();
                    let by_height = db.get_block_info_by_height(height)?;
                    ensure!(
                        by_height.0 == first
                            && by_height.1 == last
                            && bcs::to_bytes(&by_height.2)? == bcs::to_bytes(&block)?,
                        "block pointer"
                    );
                    let metadata = db.get_transaction_by_version(first, end, true)?;
                    metadata.verify(li)?;
                    let markers = metadata
                        .events
                        .as_ref()
                        .context("metadata events")?
                        .iter()
                        .filter_map(|ev| {
                            libra2_types::account_config::NewBlockEvent::try_from(ev).ok()
                        })
                        .collect::<Vec<_>>();
                    ensure!(
                        markers.len() == 1 && bcs::to_bytes(&markers[0])? == bcs::to_bytes(&block)?,
                        "block event"
                    );
                    let (hash, epoch, round, proposer) = match &metadata.transaction {
                        Transaction::BlockMetadata(b) => {
                            (b.id(), b.epoch(), b.round(), b.proposer())
                        },
                        Transaction::BlockMetadataExt(b) => {
                            (b.id(), b.epoch(), b.round(), b.proposer())
                        },
                        _ => bail!("missing block metadata"),
                    };
                    ensure!(
                        hash == block.hash()?
                            && epoch == block.epoch()
                            && round == block.round()
                            && proposer == block.proposer(),
                        "metadata mismatch"
                    );
                    let containing = json!({"epoch":epoch,"round":round,"proposer":hex::encode(proposer.into_bytes()),
                        "height":height,"hash":hash.to_hex_literal(),"first":first,"last":last,
                        "metadata_hash":metadata.transaction.hash().to_hex_literal(),
                        "timestamp_us":block.proposed_time(),"failed_proposer_indices":block.failed_proposer_indices()});
                    let payer = (0..3)
                        .find(|i| user.sender() == parties[*i])
                        .context("gas account")?;
                    ensure!(user.sequence_number() == sequences[payer], "gas sequence");
                    sequences[payer] += 1;
                    let txid = tx.hash().to_hex_literal();
                    let txp = db.get_transaction_by_version(version, end, true)?;
                    let proof = txp.proof.clone();
                    let evidence = Evidence {
                        tx: (txp, li.transaction_accumulator_hash(), out).into(),
                        proof,
                        ledger: head.clone(),
                        transitions: epochs.ledger_info_with_sigs.clone(),
                    };
                    let mut row = attest(c, &evidence, &txid)?;
                    let TransactionPayload::EntryFunction(call) = user.payload() else {
                        bail!("unexpected payload")
                    };
                    ensure!(
                        call.module().name().as_str() == "agent_wallet"
                            && call.module().address() == &AccountAddress::ONE,
                        "unexpected route"
                    );
                    if row["success"] == true && call.function().as_str() == "settle" {
                        let id = hex::encode(bcs::from_bytes::<Vec<u8>>(
                            call.args().get(7).context("id")?,
                        )?);
                        row = verify(c, &evidence, &txid, &id)?;
                        ensure!(
                            seen.insert(id)
                                && row["count"] == seen.len()
                                && row["before"] == capital
                                && row["generation"] == m.generation
                                && row["authorizer"] == hex::encode(&m.approver)
                                && m.state == 0
                                && w.get_write_op(&mandate).is_none(),
                            "authority or uniqueness"
                        );
                        capital = row["balance"].as_u64().context("balance")?;
                        let provider = row["provider"].as_u64().context("provider")? as usize;
                        balances[provider] += row["amount"].as_u64().context("amount")?;
                        balances[3] += row["verification"].as_u64().context("verification")?;
                        balances[4] += row["coordination"].as_u64().context("coordination")?;
                    } else {
                        ensure!(w.get_write_op(&vault).is_none(), "unattributed vault write");
                        if row["success"] == true {
                            ensure!(
                                payer == 0
                                    && call.function().as_str() == "administer"
                                    && m.state != 2
                                    && call.args().len() == 4,
                                "administration"
                            );
                            ensure!(
                                call.args()[0] == bcs::to_bytes(&m.domain)?
                                    && call.args()[1] == bcs::to_bytes(&m.generation)?,
                                "admin version"
                            );
                            m.generation += 1;
                            m.state = bcs::from_bytes(&call.args()[2])?;
                            if m.state == 0 {
                                m.approver = bcs::from_bytes(&call.args()[3])?;
                            }
                            let bytes = w
                                .get_write_op(&mandate)
                                .context("admin write")?
                                .as_state_value_opt()
                                .context("mandate deleted")?;
                            ensure!(
                                m.state <= 2 && m == bcs::from_bytes(bytes.bytes())?,
                                "admin state"
                            );
                        } else {
                            ensure!(
                                w.get_write_op(&mandate).is_none(),
                                "failed call changed mandate"
                            );
                        }
                    }
                    let fee = row["gas"].as_u64().context("gas")?;
                    gas[payer] += fee;
                    balances[payer] = balances[payer].checked_sub(fee).context("gas deficit")?;
                    // Replica tips may differ by a few empty blocks.
                    events.push(json!({"block":containing,"version":version,"tx_hash":txid,"id":row["id"],"payer":payer,
                        "sequence":user.sequence_number(),"gas":fee,"status":row["execution"],
                        "principal":row["principal"],"count":seen.len(),"balance":capital,"generation":m.generation}));
                } else {
                    ensure!(
                        w.get_write_op(&mandate).is_none() && w.get_write_op(&vault).is_none(),
                        "unexpected write"
                    );
                }
                for (i, addr) in parties.iter().enumerate() {
                    ensure!(
                        store_write(w, *addr)?.unwrap_or(old[i]) == balances[i],
                        "unexpected native balance at {version} account {i}"
                    );
                }
            }
            start += batch.get_num_outputs() as u64;
        }
        ensure!(
            balances.iter().sum::<u64>() + capital + gas.iter().sum::<u64>() == 300_000_000_002,
            "conservation"
        );
        let history = json!({"events":events,"balances":balances,"gas":gas,"vault":capital,"unique_ids":seen.len(),
           "sequences":sequences,"generation":m.generation,"state":m.state});
        if let Some(previous) = &golden {
            ensure!(previous == &history, "economic histories diverged");
        } else {
            golden = Some(history);
        }
        tips.push(json!({"replica":n,"signers":head.get_num_voters(),"version":end,"epoch":li.epoch(),"root":li.transaction_accumulator_hash().to_hex_literal()}));
    }
    Ok(
        json!({"status":"VERIFIED","tips":tips,"history":golden,"initial":300_000_000_002u64,"asset":ASSET}),
    )
}

// XII: export observations independently of the election implementation.
// No signer access, REST reads or schedule log inputs. Only open stopped lab DBs.
pub(super) fn observations(d: &Path, c: &Config, seat: usize) -> Result<Value> {
    use libra2_config::config::{
        StorageDirPaths, BUFFERED_STATE_TARGET_ITEMS, DEFAULT_MAX_NUM_NODES_PER_LRU_CACHE_SHARD,
        NO_OP_STORAGE_PRUNER_CONFIG,
    };
    use libra2_db::Libra2DB;
    use libra2_storage_interface::DbReader;
    ensure!(seat < 7);
    let db = Libra2DB::open(
        StorageDirPaths::from_path(d.join(format!("nodes/{seat}/db"))),
        true,
        NO_OP_STORAGE_PRUNER_CONFIG,
        Default::default(),
        false,
        BUFFERED_STATE_TARGET_ITEMS,
        DEFAULT_MAX_NUM_NODES_PER_LRU_CACHE_SHARD,
        None,
    )?;
    let head = db.get_latest_ledger_info()?;
    let li = head.ledger_info();
    let end = li.version();
    ensure!(end < 100_000, "lab history limit");
    let epochs = db.get_epoch_ending_ledger_infos(0, li.epoch())?;
    ensure!(!epochs.more);
    let chain = epochs.ledger_info_with_sigs;
    committee(c, &chain, &head)?;
    let mut boundaries = vec![];
    // The epoch query excludes the head's epoch. When shutdown lands exactly
    // on reconfiguration, the certified head itself authorizes the next roster.
    let terminal = if let Some(next) = li.next_epoch_state() {
        let previous = chain
            .last()
            .context("missing previous boundary")?
            .ledger_info()
            .next_epoch_state()
            .context("missing previous roster")?;
        ensure!(
            next.epoch == previous.epoch + 1 && next.verifier == previous.verifier,
            "terminal committee changed"
        );
        Some(&head)
    } else {
        None
    };
    for entry in chain.iter().chain(terminal) {
        let b = entry.ledger_info();
        let roster = &b.next_epoch_state().context("closed epoch")?.verifier;
        let seats = roster
            .get_ordered_account_addresses()
            .iter()
            .map(|a| hex::encode(a.into_bytes()))
            .collect::<Vec<_>>();
        boundaries.push(json!([b.version(), seats]));
    }
    let key = libra2_types::account_config::new_block_event_key();
    let mut blocks = vec![];
    let mut users = vec![];
    for version in 0..=end {
        let tx = db.get_transaction_by_version(version, end, true)?;
        tx.verify(li)?;
        ensure!(tx.version == version);
        if version == 0 {
            ensure!(digest(&tx.transaction) == c.anchor.genesis);
        }
        let events = tx.events.as_ref().context("events")?;
        let info = tx.proof.transaction_info();
        let hashes = events.iter().map(CryptoHash::hash).collect::<Vec<_>>();
        ensure!(
            info.event_root_hash() == InMemoryEventAccumulator::from_leaves(&hashes).root_hash()
        );
        for ev in events.iter().filter(|e| e.event_key() == Some(&key)) {
            let (first, _, b) = db.get_block_info_by_version(version)?;
            ensure!(
                first == version && bcs::to_bytes(&b)? == ev.event_data(),
                "block binding"
            );
            blocks.push(json!([
                version,
                b.epoch,
                b.height,
                hex::encode(b.proposer.into_bytes()),
                b.failed_proposer_indices
            ]));
        }
        if let Transaction::UserTransaction(user) = &tx.transaction {
            user.verify_signature()?;
            ensure!(user.chain_id() == ChainId::test());
            let fee_events = events
                .iter()
                .filter(|ev| ev.type_tag() == &*FEE_STATEMENT_EVENT_TYPE)
                .collect::<Vec<_>>();
            ensure!(fee_events.len() == 1);
            let fee: FeeStatement = bcs::from_bytes(fee_events[0].event_data())?;
            ensure!(fee.gas_used() == info.gas_used());
            let gas = fee
                .gas_used()
                .checked_mul(user.gas_unit_price())
                .context("gas")?;
            let TransactionPayload::EntryFunction(call) = user.payload() else {
                bail!("unrecognized lab payload")
            };
            users.push(json!({"version":version,"sender":hex::encode(user.sender().into_bytes()),
                "sequence":user.sequence_number(),"gas":gas,"refund":fee.storage_fee_refund(),
                "hash":tx.transaction.hash().to_hex_literal(),"success":info.status()==&ExecutionStatus::Success,
                "module":call.module().to_string(),"function":call.function().as_str(),
                "args":call.args().iter().map(hex::encode).collect::<Vec<_>>()}));
        }
    }
    Ok(
        json!({"waypoint":c.anchor.waypoint,"end":end,"boundaries":boundaries,"blocks":blocks,"users":users}),
    )
}
