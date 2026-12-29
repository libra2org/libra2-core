// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

use libra2_crypto::signing_message;
use libra2_types::{
    chain_id::ChainId,
    transaction::{EntryFunction, RawTransaction, RawTransactionWithData},
    validator_signer::ValidatorSigner,
    validator_verifier::{ValidatorConsensusInfo, ValidatorVerifier},
};
use move_core_types::{
    account_address::AccountAddress as Addr, identifier::Identifier, language_storage::ModuleId,
};

fn main() {
    let a = |i: u8| Addr::from_hex_literal(&format!("0x{i:x}")).unwrap();
    let call = EntryFunction::new(
        ModuleId::new(a(1), Identifier::new("libra2_account").unwrap()),
        Identifier::new("transfer").unwrap(),
        vec![],
        vec![a(3).to_vec(), 9u64.to_le_bytes().to_vec()],
    );
    let tx =
        RawTransaction::new_entry_function(a(2), 7, call, 2000, 100, 2000000000, ChainId::new(4));
    let multi = RawTransactionWithData::new_multi_agent(tx.clone(), vec![a(4)]);
    let payer = RawTransactionWithData::new_fee_payer(tx.clone(), vec![a(4)], a(5));
    for m in [
        signing_message(&tx).unwrap(),
        signing_message(&multi).unwrap(),
        signing_message(&payer).unwrap(),
    ] {
        println!("{} {}", hex::encode(&m[32..]), hex::encode(&m));
    }
    let voters: Vec<_> = (0..7)
        .map(|_| ValidatorSigner::random(Addr::random().into_bytes()))
        .collect();
    let committee = ValidatorVerifier::new(
        voters
            .iter()
            .map(|v| ValidatorConsensusInfo::new(v.author(), v.public_key(), 1))
            .collect(),
    );
    assert_eq!(committee.total_voting_power(), 7);
    assert_eq!(committee.quorum_voting_power(), 5);
    let sigs: Vec<_> = voters
        .iter()
        .map(|v| (v.author(), v.sign(&tx).unwrap()))
        .collect();
    for mask in 1..128u32 {
        let agg = committee
            .aggregate_signatures(
                sigs.iter()
                    .enumerate()
                    .filter(|(i, _)| mask & (1 << i) != 0)
                    .map(|(_, (k, v))| (k, v)),
            )
            .unwrap();
        assert_eq!(
            committee.verify_multi_signatures(&tx, &agg).is_ok(),
            mask.count_ones() >= 5
        );
        assert!(committee.verify_multi_signatures(&multi, &agg).is_err());
    }
    let duplicate = committee
        .aggregate_signatures(sigs[..4].iter().chain(&sigs[0..1]).map(|(a, s)| (a, s)))
        .unwrap();
    assert!(committee.verify_multi_signatures(&tx, &duplicate).is_err());
    println!("127 distinct signer sets checked, incorrect message and duplicate signer rejected");
}
