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

// Digest of the preregistered pilot and scored binary's policy at 2c84eab27572.
// This is an offline read allowlist, never a second option for VM initialization.
pub(super) const STUDY_POLICY: [u8; 32] = [
    209, 104, 27, 192, 80, 236, 218, 22, 229, 214, 208, 36, 45, 39, 83, 75, 243, 58, 29, 93, 195,
    48, 70, 40, 128, 183, 112, 128, 167, 181, 203, 9,
];

pub fn audit(d: &Path, pinned: &str) -> Result<()> {
    audit_state(d, pinned, false)
}

/// Require genesis and zero successful user operations on all seven replicas.
/// Never classify a failed launch as an operating deployment.
#[allow(dead_code)]
pub fn audit_unopened(d: &Path, pinned: &str) -> Result<()> {
    audit_state(d, pinned, true)
}

fn audit_state(d: &Path, pinned: &str, unopened: bool) -> Result<()> {
    let c = config(d, true)?;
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
        let genesis = db.get_transaction_by_version(0, end, false)?;
        genesis.verify(li)?;
        ensure!(digest(&genesis.transaction) == c.anchor.genesis, "genesis");
        let root = genesis
            .proof
            .transaction_info()
            .ensure_state_checkpoint_hash()?;
        let (val, branch) = db.get_state_value_with_proof_by_version(&book, 0)?;
        branch.verify(root, *book.crypto_hash_ref(), val.as_ref())?;
        let mut m = Book::audit_origin(&c.charter)?;
        ensure!(
            val.context("genesis resource")?.bytes() == &bcs::to_bytes(&m.profile()?)?,
            "initial amounts"
        );
        let mut now = 0u64;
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
                let request: Packet =
                    serde_json::from_slice(&bcs::from_bytes::<Vec<u8>>(&call.args()[1])?)?;
                let actor = request.2 as usize;
                ensure!(actor < 3 && request.0 .0 == network(&c)?, "domain");
                let raw = write
                    .context("missing write")?
                    .as_state_value_opt()
                    .context("deleted")?;
                let expected: Profile = bcs::from_bytes(raw.bytes())?;
                let revision = m.rev + 1;
                m = Book::decode(&expected)?;
                ensure!(
                    m.deployment == network(&c)?
                        && m.charter == hex::encode(c.anchor.charter)
                        && m.rev == revision,
                    "state"
                );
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
                events.push(json!({"revision":m.rev,"actor":actor,"cash":m.cash,"retained":m.retained,"escrow":expected.escrow,"version":version,"time_us":now,"gas":tx.proof.transaction_info().gas_used(),"hash":user.committed_hash().to_hex_literal(),"packet":request,"book":m,"raw":hex::encode(raw.bytes())}));
            }
            start += batch.get_num_outputs() as u64;
        }
        ensure!(
            db.get_state_value_by_version(&book, end)?
                .context("end")?
                .bytes()
                == &bcs::to_bytes(&m.profile()?)?
                && (m.rev == 0) == unopened,
            "terminal"
        );
        if n == 0 {
            println!(
                "{}",
                json!({"events":events,"terminal":m,"anchor":c.anchor,"state":digest(&m)})
            );
            golden = Some(events);
        } else {
            ensure!(golden.as_ref() == Some(&events), "replica history mismatch");
        }
        println!(
            "{}",
            json!({"replica":n,"version":end,"epoch":li.epoch(),"power":70,"threshold":47,"verified":m.rev,"cash":m.cash,"escrow":m.escrow,"status":"PASS"})
        );
    }
    Ok(())
}
