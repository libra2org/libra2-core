// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! The service checks a signed native transaction and its exact write independently.
//! The local supervisor pins the fresh deployment at bootstrap. Epoch rollover
//! beyond the initial reconfiguration requires a fresh chain of epoch proofs.
use super::*;
use libra2_crypto::hash::CryptoHash;
use libra2_rest_client::libra2_api_types::TransactionOnChainData;
use libra2_types::{
    epoch_change::Verifier, ledger_info::LedgerInfoWithSignatures as Ledger,
    proof::TransactionInfoWithProof, state_store::state_key::StateKey,
};
use std::{
    io::Read,
    net::{SocketAddr, TcpStream},
};
type Certificate = (TransactionInfoWithProof, Ledger);
pub(super) fn certificate(addr: SocketAddr, version: u64) -> Result<Certificate> {
    ensure!(addr.ip().is_loopback(), "nonlocal backup endpoint");
    let mut stream = TcpStream::connect_timeout(&addr, Duration::from_secs(2))?;
    stream.set_read_timeout(Some(Duration::from_secs(3)))?;
    write!(
        stream,
        "GET /state_root_proof/{version} HTTP/1.0\r\nHost: {addr}\r\nConnection: close\r\n\r\n"
    )?;
    let mut raw = Vec::new();
    stream.take(32768).read_to_end(&mut raw)?;
    let n = raw
        .windows(4)
        .position(|x| x == b"\r\n\r\n")
        .context("backup response")?;
    ensure!(
        raw.starts_with(b"HTTP/1.0 200 ") || raw.starts_with(b"HTTP/1.1 200 "),
        "proof unavailable"
    );
    let c: Certificate = bcs::from_bytes(&raw[n + 4..])?;
    c.0.verify(c.1.ledger_info(), version)?;
    Ok(c)
}
pub(super) fn verify_chain(pin: Waypoint, g: &Ledger, first: &Ledger, head: &Ledger) -> Result<()> {
    pin.verify(g.ledger_info())?;
    let initial = g
        .ledger_info()
        .next_epoch_state()
        .context("missing validator set")?;
    if head.ledger_info().epoch() == initial.epoch {
        return initial.verify(head);
    }
    initial.verify(first)?;
    let current = first
        .ledger_info()
        .next_epoch_state()
        .context("missing epoch boundary")?;
    ensure!(current.verifier == initial.verifier, "changed committee");
    current.verify(head)
}
pub(super) fn guard(
    journal: &Path,
    s: &State,
    trust: &mut Option<(Waypoint, AccountAddress)>,
) -> Result<()> {
    if trust.is_none() {
        let file = journal.parent().context("journal")?.join("trust.json");
        let t: serde_json::Value = serde_json::from_slice(&fs::read(file)?)?;
        ensure!(
            t["charter_sha256_bcs"] == hex::encode(genesis_v2::digest(&s.charter)),
            "foreign charter"
        );
        *trust = Some((
            t["waypoint"].as_str().context("pin")?.parse()?,
            AccountAddress::from_hex_literal(t["relay"].as_str().context("relay")?)?,
        ));
    }
    let (pin, relay) = trust.context("untrusted deployment")?;
    let data = fs::read(journal.join("committed.bcs"))?;
    ensure!(data.len() <= 131072, "claim proof bound");
    let (g, first, (proof, head), receipt): (Ledger, Ledger, Certificate, TransactionOnChainData) =
        bcs::from_bytes(&data)?;
    verify_chain(pin, &g, &first, &head)?;
    proof.verify(head.ledger_info(), receipt.version)?;
    let info = proof.transaction_info();
    ensure!(
        info.status() == &ExecutionStatus::Success
            && receipt.transaction.hash() == info.transaction_hash()
            && receipt.changes.hash() == info.state_change_hash(),
        "invalid native receipt"
    );
    let key = StateKey::resource(&AccountAddress::ONE, &BOOK.parse()?)?;
    let raw = receipt
        .changes
        .get_write_op(&key)
        .context("no profile change")?
        .as_state_value_opt()
        .context("deleted")?;
    ensure!(
        raw.bytes() == &bcs::to_bytes(&Profile::new(relay.into_bytes(), s)?)?,
        "wrong service state"
    );
    let job = s.pending.as_ref().context("no pending claim")?;
    ensure!(job.claim.is_some() && job.left > 0, "missing claim");
    s.right(job.id)?;
    Ok(())
}
