// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Independent read-only verification against stopped validator databases.
#![forbid(unsafe_code)]
use anyhow::{bail, ensure, Context, Result};
use genesis_v2::{digest, Profile, Request, State};
use libra2_config::config::{
    NodeConfig, BUFFERED_STATE_TARGET_ITEMS, DEFAULT_MAX_NUM_NODES_PER_LRU_CACHE_SHARD,
    NO_OP_STORAGE_PRUNER_CONFIG,
};
use libra2_db::Libra2DB;
use libra2_storage_interface::DbReader;
use libra2_types::{
    account_address::AccountAddress,
    epoch_change::Verifier,
    state_store::state_key::StateKey,
    transaction::{ExecutionStatus, Transaction, TransactionPayload},
    waypoint::Waypoint,
};
use serde::Deserialize;
use std::{fs, path::Path};
#[derive(Deserialize)]
struct Record {
    request: Request,
    state: String,
    revision: u64,
}
fn main() -> Result<()> {
    let a: Vec<_> = std::env::args().collect();
    ensure!(
        a.len() == 4,
        "genesis-proof PUBLIC_DIR PRIVATE_DIR PINNED_WAYPOINT"
    );
    let public = Path::new(&a[1]);
    let private = Path::new(&a[2]);
    let pin: Waypoint = a[3].parse()?;
    let trust: serde_json::Value = serde_json::from_slice(&fs::read(public.join("trust.json"))?)?;
    ensure!(trust["waypoint"] == a[3], "waypoint");
    let relay = AccountAddress::from_hex_literal(trust["relay"].as_str().context("relay")?)?;
    let book = StateKey::resource(&AccountAddress::ONE, &"0x1::genesis_v2::Profile".parse()?)?;
    let versions: Vec<u64> = fs::read_to_string(public.join("versions.tsv"))?
        .lines()
        .map(|l| {
            l.split_whitespace()
                .nth(1)
                .context("version")?
                .parse()
                .map_err(Into::into)
        })
        .collect::<Result<_>>()?;
    let receipt_text = fs::read_to_string(public.join("versions.tsv"))?;
    let receipt_rows: Vec<Vec<&str>> = receipt_text
        .lines()
        .map(|s| s.split_whitespace().collect())
        .collect();
    let rows: Vec<Record> = fs::read_to_string(public.join("requests.jsonl"))?
        .lines()
        .map(serde_json::from_str)
        .collect::<Result<_, _>>()?;
    ensure!(
        !rows.is_empty()
            && versions.len() == rows.len()
            && versions.windows(2).all(|p| p[0] < p[1]),
        "versions"
    );
    let final_state: State = serde_json::from_slice(&fs::read(public.join("final.json"))?)?;
    let genesis: State = serde_json::from_slice(&fs::read(public.join("genesis.json"))?)?;
    for replica in 0..7 {
        let conf = NodeConfig::load_from_path(private.join(format!("{replica}/node.yaml")))?;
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
        ensure!(
            end >= *versions.last().unwrap() && li.epoch() >= 1,
            "stale ledger"
        );
        let genesis_li = db.get_epoch_ending_ledger_info(0)?;
        pin.verify(genesis_li.ledger_info())?;
        let initial = genesis_li
            .ledger_info()
            .next_epoch_state()
            .context("roster")?;
        let v = &initial.verifier;
        ensure!(
            v.len() == 7
                && v.get_ordered_account_addresses()
                    .iter()
                    .all(|a| v.get_voting_power(a) == Some(v.total_voting_power() as u64 / 7)),
            "power"
        );
        let mut epoch = initial.clone();
        if li.epoch() > epoch.epoch {
            let proof = db.get_epoch_ending_ledger_infos(epoch.epoch, li.epoch())?;
            ensure!(!proof.more, "incomplete epoch proof");
            for change in proof.ledger_info_with_sigs {
                epoch.verify(&change)?;
                epoch = change
                    .ledger_info()
                    .next_epoch_state()
                    .context("epoch")?
                    .clone();
                ensure!(epoch.verifier == initial.verifier, "committee changed");
            }
        }
        epoch.verify(&head)?;
        let genesis_tx = db.get_transaction_by_version(0, end, false)?;
        genesis_tx.verify(li)?;
        ensure!(
            hex::encode(digest(&genesis_tx.transaction)) == trust["genesis_sha256_bcs"],
            "genesis digest"
        );
        let ids: std::collections::BTreeSet<_> = v
            .get_ordered_account_addresses()
            .iter()
            .map(|addr| digest(&v.get_public_key(addr).unwrap().to_bytes().to_vec()))
            .collect();
        ensure!(
            ids == genesis.charter.seats.into_iter().collect(),
            "seat binding"
        );
        ensure!(
            hex::encode(digest(&genesis.charter)) == trust["charter_sha256_bcs"],
            "charter"
        );
        let root = genesis_tx
            .proof
            .transaction_info()
            .ensure_state_checkpoint_hash()?;
        let (value, branch) = db.get_state_value_with_proof_by_version(&book, 0)?;
        branch.verify(root, *book.crypto_hash_ref(), value.as_ref())?;
        let expected_genesis = Profile::new(relay.into_bytes(), &genesis)?;
        ensure!(
            value.context("no genesis profile")?.bytes() == &bcs::to_bytes(&expected_genesis)?,
            "wrong genesis profile"
        );
        if replica == 0 {
            fs::write(
                public.join("genesis-proof.bcs"),
                bcs::to_bytes(&(&genesis_tx, branch, expected_genesis))?,
            )?;
        }
        // The database buffers intermediate tree roots. Every committed write is
        // covered by its transaction info hash and the signed accumulator root.
        let mut start = 1;
        let mut found = 0;
        while start <= end {
            let batch = db.get_transaction_outputs(start, (end - start + 1).min(128), end)?;
            batch.verify(li, Some(start))?;
            ensure!(batch.get_num_outputs() > 0, "missing range");
            for (offset, (txn, output)) in batch
                .get_output_list_with_proof()
                .transactions_and_outputs
                .iter()
                .enumerate()
            {
                let version = start + offset as u64;
                let write = output.write_set().get_write_op(&book);
                if write.is_some() || matches!(txn, Transaction::UserTransaction(_)) {
                    ensure!(
                        versions.get(found) == Some(&version),
                        "unreported transaction at {version}"
                    );
                    let raw = write
                        .context("missing write")?
                        .as_state_value_opt()
                        .context("deleted profile")?;
                    let state: State = bcs::from_bytes(&hex::decode(&rows[found].state)?)?;
                    ensure!(
                        raw.bytes() == &bcs::to_bytes(&Profile::new(relay.into_bytes(), &state)?)?,
                        "bad write at {version}"
                    );
                    ensure!(
                        db.get_state_value_by_version(&book, version)?.as_ref() == Some(raw),
                        "db disagreement at {version}"
                    );
                    found += 1;
                }
            }
            if replica == 0 {
                fs::write(
                    public.join(format!("range-{start}.bcs")),
                    bcs::to_bytes(&batch)?,
                )?;
            }
            start += batch.get_num_outputs() as u64;
        }
        ensure!(found == rows.len(), "missing updates");

        for (i, (row, &version)) in rows.iter().zip(&versions).enumerate() {
            ensure!(row.revision == i as u64 + 1, "request index");
            let tx = db.get_transaction_by_version(version, end, false)?;
            tx.verify(li)?;
            ensure!(
                tx.proof.transaction_info().status() == &ExecutionStatus::Success,
                "failed receipt"
            );
            let state: State = bcs::from_bytes(&hex::decode(&row.state)?)?;
            let Transaction::UserTransaction(user) = &tx.transaction else {
                bail!("wrong transaction type")
            };
            user.verify_signature()?;
            let fields = &receipt_rows[i];
            let hash = user.committed_hash();
            ensure!(
                fields.len() == 5
                    && fields[0].parse::<u64>()? == row.revision
                    && fields[2].parse::<u64>()? == tx.proof.transaction_info().gas_used()
                    && fields[3].parse::<u64>().is_ok()
                    && user.gas_unit_price() == 100
                    && (fields[4] == hash.to_hex_literal() || fields[4] == hash.to_string()),
                "fee or hash mismatch at {version}"
            );
            // Old one-order logs printed the short display hash. The full hash is
            // authenticated by tx.verify and checked against every proof above.

            let TransactionPayload::EntryFunction(call) = user.payload() else {
                bail!("wrong payload")
            };
            let expected = Profile::new(relay.into_bytes(), &state)?;
            ensure!(
                user.sender() == relay
                    && user.sequence_number() == i as u64
                    && call.module().address() == &AccountAddress::ONE
                    && call.module().name().as_str() == "genesis_v2"
                    && call.function().as_str() == "step"
                    && call.args() == expected.args(&row.request)?,
                "substitution"
            );
            if i + 1 == rows.len() {
                ensure!(state == final_state, "terminal state");
            }
            if replica == 0 {
                fs::write(
                    public.join(format!("txn-{version}.bcs")),
                    bcs::to_bytes(&tx)?,
                )?;
            }
        }
        let terminal = db
            .get_state_value_by_version(&book, end)?
            .context("missing terminal profile")?;
        ensure!(
            terminal.bytes() == &bcs::to_bytes(&Profile::new(relay.into_bytes(), &final_state)?)?,
            "tip mismatch"
        );
        fs::write(
            public.join(format!("ledger-{replica}.bcs")),
            bcs::to_bytes(&(&genesis_li, &head))?,
        )?;
        println!("replica={replica} epoch={} signed_version={end} seats=7 power={} threshold={} verified={}",li.epoch(),v.total_voting_power(),v.quorum_voting_power(),rows.len());
    }
    Ok(())
}
