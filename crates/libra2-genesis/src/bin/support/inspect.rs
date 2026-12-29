// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Independent read-only reconciliation. No call to Market::next, choose, or VM validation.
use super::*;
use libra2_config::config::{
    NodeConfig, BUFFERED_STATE_TARGET_ITEMS, DEFAULT_MAX_NUM_NODES_PER_LRU_CACHE_SHARD,
    NO_OP_STORAGE_PRUNER_CONFIG,
};
use libra2_db::Libra2DB;
use libra2_storage_interface::DbReader;
use libra2_types::{
    epoch_change::Verifier,
    transaction::{Transaction, TransactionPayload},
};
use sha2::{Digest, Sha256};
fn check(s: &mut Market, r: &Signed, expected: &Anchor, now: u64) -> Result<()> {
    let intent = &r.intent;
    let a = intent.actor as usize;
    let role = usize::from(matches!(
        intent.action,
        Action::Claim(_) | Action::Deliver(..)
    ));
    ensure!(
        a < 3
            && intent.deployment == expected.id()
            && intent.revision == s.rev + 1
            && intent.previous == digest(s)
            && intent.role as usize == role
            && intent.generation == 0
            && now < intent.until,
        "bad context"
    );
    let principals = if s.rev == 0 { vec![0, 1, 2] } else { vec![a] };
    ensure!(principals.len() == r.signatures.len(), "number of signers");
    for (i, sig) in principals.into_iter().zip(&r.signatures) {
        let id = &s.charter.founders[i];
        ensure!(
            id.generation == 0
                && id.status == Status::Active
                && id.measurement == policy()
                && id.until >= intent.revision,
            "identity"
        );
        genesis_v2::verify(
            &id.roles[role],
            &digest(&("LIBRA2::GENESIS::0.2.1::INTENT", intent)),
            sig,
        )?;
    }
    match &intent.action {
        Action::Activate(v) => {
            ensure!(
                s.rev == 0 && a == 0 && v == expected && intent.until == u64::MAX,
                "activation"
            );
            s.anchor = Some(v.clone());
        },
        Action::Reserve(t) => {
            ensure!(
                s.anchor.as_ref() == Some(expected)
                    && s.orders.len() < 8
                    && s.orders
                        .iter()
                        .all(|o| matches!(o.phase, Phase::Paid(_) | Phase::Refunded)),
                "unclosed"
            );
            ensure!(
                s.orders
                    .iter()
                    .filter(|o| o.terms.buyer == intent.actor)
                    .count()
                    < 3
                    && !s
                        .orders
                        .iter()
                        .any(|o| o.terms.buyer == intent.actor && o.terms.artifact == t.artifact),
                "replay"
            );
            ensure!(
                t.price == 9
                    && t.buyer as usize == a
                    && t.seller != t.buyer
                    && matches!((t.service, t.seller), (1, 1) | (2, 2))
                    && t.deadline == intent.until
                    && t.deadline - now <= 12_000_000
                    && (1..=512).contains(&t.artifact.len())
                    && (1..=512).contains(&t.size),
                "terms"
            );
            let earned = s.retained[a].min(9);
            s.cash[a] = s.cash[a].checked_sub(9).context("negative balance")?;
            s.retained[a] -= earned;
            s.orders.push(Ticket {
                terms: t.clone(),
                earned,
                phase: Phase::Reserved,
            });
        },
        action => {
            let p = s.orders.last_mut().context("no reserve")?;
            let t = &p.terms;
            ensure!(
                matches!(p.phase, Phase::Reserved | Phase::Claimed),
                "double use"
            );
            let capability = digest(&("LIBRA2::CAP::021", expected.id(), t));
            match action {
                Action::Claim(id) => {
                    ensure!(
                        *id == capability
                            && p.phase == Phase::Reserved
                            && t.seller == intent.actor
                            && intent.until == t.deadline,
                        "claim"
                    );
                    p.phase = Phase::Claimed;
                },
                Action::Deliver(id, verdict) => {
                    let result = Key::from(Sha256::digest(&t.artifact)) == t.expected
                        && t.size == t.artifact.len() as u64;
                    ensure!(
                        *id == capability
                            && p.phase == Phase::Claimed
                            && t.seller == intent.actor
                            && *verdict == result
                            && intent.until == t.deadline,
                        "payment"
                    );
                    p.phase = Phase::Paid(result);
                    s.cash[a] += 9;
                    s.retained[a] += 9;
                },
                Action::Expire(id) => {
                    ensure!(
                        *id == capability && now >= t.deadline && intent.until == u64::MAX,
                        "deadline"
                    );
                    let owner = t.buyer as usize;
                    s.cash[owner] += 9;
                    s.retained[owner] += p.earned;
                    p.phase = Phase::Refunded;
                },
                _ => bail!("illegal"),
            }
        },
    }
    s.rev += 1;
    s.sequence[a] += 1;
    s.last = intent.actor;
    Ok(())
}
pub fn audit(d: &Path, pinned: &str) -> Result<()> {
    let c = config(d)?;
    ensure!(c.anchor.waypoint == pinned, "untrusted deployment");
    let pin: Waypoint = pinned.parse()?;
    let book = StateKey::resource(&AccountAddress::ONE, &BOOK.parse()?)?;
    let clock = StateKey::resource(
        &AccountAddress::ONE,
        &"0x1::timestamp::CurrentTimeMicroseconds".parse()?,
    )?;
    let mut golden = None;
    for n in 0..7 {
        let conf = NodeConfig::load_from_path(d.join(format!("nodes/{n}/node.yaml")))?;
        let db = Libra2DB::open(
            conf.storage.get_dir_paths(),
            true,
            NO_OP_STORAGE_PRUNER_CONFIG,
            conf.storage.rocksdb_configs,
            false,
            BUFFERED_STATE_TARGET_ITEMS,
            DEFAULT_MAX_NUM_NODES_PER_LRU_CACHE_SHARD,
            None,
        )?;
        let head = db.get_latest_ledger_info()?;
        let li = head.ledger_info();
        let end = li.version();
        let g = db.get_epoch_ending_ledger_info(0)?;
        pin.verify(g.ledger_info())?;
        let first = g.ledger_info().next_epoch_state().context("bootstrap")?;
        let v = &first.verifier;
        ensure!(
            v.len() == 7
                && v.quorum_voting_power() == 47
                && v.get_ordered_account_addresses()
                    .iter()
                    .all(|a| v.get_voting_power(a) == Some(10)
                        && c.charter
                            .seats
                            .contains(&digest(&v.get_public_key(a).unwrap().to_bytes().to_vec()))),
            "committee"
        );
        let mut epoch = first.clone();
        if li.epoch() > epoch.epoch {
            let changes = db.get_epoch_ending_ledger_infos(epoch.epoch, li.epoch())?;
            ensure!(!changes.more, "partial proof");
            for change in changes.ledger_info_with_sigs {
                epoch.verify(&change)?;
                epoch = change
                    .ledger_info()
                    .next_epoch_state()
                    .context("epoch")?
                    .clone();
                ensure!(epoch.verifier == first.verifier, "authority");
            }
        }
        epoch.verify(&head)?;
        let ratchet = TrustedState::from_epoch_waypoint(Waypoint::new_any(li));
        ensure!(
            ratchet
                .verify_and_ratchet_inner(&g, &EpochChangeProof::new(vec![], false))
                .is_err(),
            "checkpoint rollback"
        );
        if n == 0 && d.join("coordinator/latest.json").exists() {
            let observer: Market = read(d.join("coordinator/latest.json"))?;
            ensure!(observer.charter == c.charter, "coordinator charter");
        }
        let genesis = db.get_transaction_by_version(0, end, false)?;
        genesis.verify(li)?;
        ensure!(digest(&genesis.transaction) == c.anchor.genesis, "genesis");
        let root = genesis
            .proof
            .transaction_info()
            .ensure_state_checkpoint_hash()?;
        let (val, branch) = db.get_state_value_with_proof_by_version(&book, 0)?;
        branch.verify(root, *book.crypto_hash_ref(), val.as_ref())?;
        let mut m = Market {
            charter: c.charter.clone(),
            anchor: None,
            rev: 0,
            cash: [300, 0, 0],
            retained: [0; 3],
            orders: vec![],
            last: 0,
            sequence: [0; 3],
        };
        ensure!(
            val.context("genesis resource")?.bytes() == &bcs::to_bytes(&m.profile()?)?,
            "initial amounts"
        );
        let mut now = 0;
        let mut start = 1;
        let mut events = vec![];
        while start <= end {
            let batch = db.get_transaction_outputs(start, (end - start + 1).min(128), end)?;
            batch.verify(li, Some(start))?;
            ensure!(batch.get_num_outputs() > 0, "truncated");
            for (offset, (txn, out)) in batch
                .get_output_list_with_proof()
                .transactions_and_outputs
                .iter()
                .enumerate()
            {
                let version = start + offset as u64;
                if let Some(op) = out.write_set().get_write_op(&clock) {
                    now = bcs::from_bytes(op.as_state_value_opt().context("clock")?.bytes())?;
                }
                let write = out.write_set().get_write_op(&book);
                let Transaction::UserTransaction(user) = txn else {
                    ensure!(write.is_none(), "unattributed change");
                    continue;
                };
                user.verify_signature()?;
                let tx = db.get_transaction_by_version(version, end, false)?;
                tx.verify(li)?;
                ensure!(
                    tx.proof.transaction_info().status() == &ExecutionStatus::Success
                        && tx.transaction == *txn
                        && user.gas_unit_price() == 100
                        && user.chain_id().id() == 4,
                    "receipt"
                );
                let TransactionPayload::EntryFunction(call) = user.payload() else {
                    bail!("bad route")
                };
                ensure!(
                    call.module().address() == &AccountAddress::ONE
                        && call.module().name().as_str() == "genesis_v2"
                        && call.function().as_str() == "step"
                        && call.args().len() == 6,
                    "ABI"
                );
                let request: Signed =
                    bcs::from_bytes(&bcs::from_bytes::<Vec<u8>>(&call.args()[1])?)?;
                check(&mut m, &request, &c.anchor, now)?;
                if n == 0 && d.join("coordinator/latest.json").exists() {
                    let observed: Market = read(d.join("coordinator/latest.json"))?;
                    if observed.rev == m.rev {
                        ensure!(observed == m, "coordinator substitution");
                    }
                }
                let actor = m.last as usize;
                let expected = m.profile()?;
                let raw = write
                    .context("missing write")?
                    .as_state_value_opt()
                    .context("deleted")?;
                ensure!(
                    raw.bytes() == &bcs::to_bytes(&expected)?
                        && m.args(&request)? == call.args()
                        && user.sender().into_bytes() == c.charter.founders[actor].roles[2]
                        && user.sequence_number() + 1 == m.sequence[actor],
                    "economic substitution"
                );
                ensure!(
                    m.cash.iter().sum::<u64>() + expected.escrow == 300
                        && (0..3).all(|i| m.retained[i] <= m.cash[i]),
                    "conservation"
                );
                events.push(json!({"revision":m.rev,"actor":actor,"cash":m.cash,"retained":m.retained,"escrow":expected.escrow,"version":version,"time_us":now,"gas":tx.proof.transaction_info().gas_used(),"hash":user.committed_hash().to_hex_literal(),"intent":hex::encode(request.intent.input()),"signature":hex::encode(&request.signatures[0]),"message":hex::encode(request.intent.message()),"role":request.intent.role,"action":request.intent.action}));
            }
            start += batch.get_num_outputs() as u64;
        }
        ensure!(
            db.get_state_value_by_version(&book, end)?
                .context("end")?
                .bytes()
                == &bcs::to_bytes(&m.profile()?)?
                && m.rev > 1
                && m.active().is_none(),
            "terminal"
        );
        if n == 0 {
            println!(
                "{}",
                json!({"events":events,"orders":m.orders,"anchor":c.anchor,"state":digest(&m)})
            );
            golden = Some(events);
        } else {
            ensure!(golden.as_ref() == Some(&events), "replica history mismatch");
        }
        println!(
            "{}",
            json!({"replica":n,"version":end,"epoch":li.epoch(),"power":70,"threshold":47,"verified":m.rev,"cash":m.cash,"escrow":0,"status":"PASS"})
        );
    }
    Ok(())
}
