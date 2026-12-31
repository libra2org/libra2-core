// SPDX-License-Identifier: Apache-2.0
#[test_only]
module institution::constitution_tests {
    use std::bcs::to_bytes as addr;
    use libra2_framework::chain_id;
    use libra2_framework::coin;
    use libra2_framework::libra2_coin::{Self, Libra2Coin};
    use libra2_framework::libra2_account;
    use libra2_framework::timestamp;
    use institution::lot;

    fun pin(): vector<u8> { addr(&@institution) }

    fun start(fw: &signer, issuer: &signer, reg: &signer, steward: &signer,
              buyer: &signer, seller: &signer) {
        chain_id::initialize_for_test(fw, 4);
        timestamp::set_time_has_started_for_testing(fw);
        let (burn, mint) = libra2_coin::initialize_for_test(fw);
        libra2_account::create_account(@institution);
        libra2_account::create_account(@0x31);
        libra2_account::create_account(@0x32);
        libra2_account::create_account(@0x41);
        libra2_account::create_account(@0x42);
        libra2_account::create_account(@0x51);
        coin::deposit(@institution, coin::mint(4240000, &mint));
        coin::deposit(@0x41, coin::mint(12000000, &mint));
        coin::destroy_burn_cap(burn);
        coin::destroy_mint_cap(mint);
        lot::form(issuer, pin(), addr(&@0x31), addr(&@0x32));
        lot::permit(reg, pin(), addr(&@0x41));
        lot::permit(steward, pin(), addr(&@0x41));
        lot::permit(reg, pin(), addr(&@0x42));
        lot::permit(steward, pin(), addr(&@0x42));
        lot::join(buyer, pin(), addr(&@0x51), 12000000);
        lot::join(seller, pin(), addr(&@0x52), 0);
        grant(buyer, @0x61, 600000);
    }

    fun grant(s: &signer, w: address, cap: u64) {
        lot::grant(s, pin(), addr(&@0x41), addr(&w), addr(&@0x42), cap, 600)
    }

    fun order(s: &signer, id: address, value: u64) {
        lot::order(s, pin(), addr(&id), addr(&@0x42), value, 53, 45)
    }

    fun settle(relay: &signer, s: &signer, id: address, correct: bool) {
        lot::deliver(s, pin(), addr(&id), if (correct) 1 else 2);
        timestamp::fast_forward_seconds(30);
        lot::resolve(relay, pin(), addr(&id))
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61, next=@0x51)]
    fun exit_and_recovery_during_dispute(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer, next: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        order(&worker, @0x71, 300000);
        lot::deliver(&seller, pin(), addr(&@0x71), 1);
        lot::hold(&buyer, pin(), addr(&@0x71));
        lot::leave(&buyer, pin(), addr(&@0x41));
        lot::rotate(&next, pin(), addr(&@0x41));
        lot::resolve(&worker, pin(), addr(&@0x71));
        lot::withdraw(&seller, pin(), addr(&@0x42), 260000);
        lot::rotate(&steward, pin(), addr(&@0x41));
        lot::withdraw(&next, pin(), addr(&@0x41), 11700000);
        assert!(coin::balance<Libra2Coin>(@0x51) == 11700000, 101);
        assert!(coin::balance<Libra2Coin>(@0x42) == 260000, 102);
        assert!(coin::balance<Libra2Coin>(@0x31) == 30000, 103);
        assert!(coin::balance<Libra2Coin>(@0x32) == 10000, 104)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61)]
    fun relay_refunds_without_funded_successor(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        order(&worker, @0x71, 300000);
        timestamp::fast_forward_seconds(91);
        lot::refund(&reg, pin(), addr(&@0x71));
        order(&worker, @0x72, 300000);
        settle(&reg, &seller, @0x72, false);
        lot::withdraw(&buyer, pin(), addr(&@0x41), 12000000);
        assert!(coin::balance<Libra2Coin>(@0x41) == 12000000, 105)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, next=@0x51)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun predecessor_cannot_withdraw(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, next: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        lot::rotate(&next, pin(), addr(&@0x41));
        lot::rotate(&steward, pin(), addr(&@0x41));
        lot::withdraw(&buyer, pin(), addr(&@0x41), 1)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61)]
    #[expected_failure(abort_code=5, location=institution::lot)]
    fun grant_expiry_is_exclusive(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        timestamp::fast_forward_seconds(600);
        order(&worker, @0x71, 120000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61)]
    #[expected_failure(abort_code=6, location=institution::lot)]
    fun escrow_is_not_free_capital(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        order(&worker, @0x71, 300000);
        lot::withdraw(&buyer, pin(), addr(&@0x41), 11700001)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun revocation_is_effective(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        lot::suspend(&buyer, pin(), addr(&@0x61));
        order(&worker, @0x71, 300000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61, next=@0x51)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun prior_generation_fails(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer, next: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        lot::rotate(&next, pin(), addr(&@0x41));
        lot::rotate(&steward, pin(), addr(&@0x41));
        order(&worker, @0x71, 300000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun steward_alone_cannot_recover(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        lot::rotate(&steward, pin(), addr(&@0x41))
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun agent_cannot_redelegate(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        grant(&worker, @0x62, 1000000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42)]
    #[expected_failure(abort_code=3, location=institution::lot)]
    fun principal_cannot_claim_other_slots(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        grant(&buyer, @0x62, 120000);
        grant(&buyer, @0x63, 120000);
        grant(&buyer, @0x64, 120000);
        grant(&buyer, @0x65, 120000);
        grant(&buyer, @0x66, 120000);
        grant(&buyer, @0x67, 120000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61, next=@0x51, other=@0x62)]
    #[expected_failure(abort_code=3, location=institution::lot)]
    fun lifetime_spend_survives_refund_and_succession(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer, next: signer, other: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        order(&worker, @0x71, 300000);
        settle(&reg, &seller, @0x71, false);
        order(&worker, @0x72, 300000);
        settle(&reg, &seller, @0x72, true);
        lot::rotate(&next, pin(), addr(&@0x41));
        lot::rotate(&steward, pin(), addr(&@0x41));
        grant(&next, @0x62, 1000000);
        order(&other, @0x73, 400000);
        order(&other, @0x74, 120000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61, other=@0x62)]
    #[expected_failure(abort_code=3, location=institution::lot)]
    fun third_open_order_fails(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer, other: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        grant(&buyer, @0x62, 1000000);
        order(&worker, @0x71, 120000);
        order(&worker, @0x72, 120000);
        order(&other, @0x73, 120000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61)]
    #[expected_failure(abort_code=3, location=institution::lot)]
    fun worker_cap_is_cumulative(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        order(&worker, @0x71, 400000);
        order(&worker, @0x72, 200001)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun worker_cannot_be_office(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        grant(&buyer, @0x31, 1000000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun successor_cannot_be_worker(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        grant(&buyer, @0x51, 120000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61)]
    #[expected_failure(abort_code=4, location=institution::lot)]
    fun duplicate_resolution(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        order(&worker, @0x71, 400000);
        settle(&reg, &seller, @0x71, true);
        lot::resolve(&worker, pin(), addr(&@0x71))
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, other=@0x62)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun join_requires_both_offices(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, other: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        lot::permit(&reg, pin(), addr(&@0x62));
        lot::join(&other, pin(), addr(&@0x53), 0)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun wrong_deployment(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        lot::leave(&buyer, addr(&@0x1235), addr(&@0x41))
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, next=@0x51)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun retirement_survives_recovery(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, next: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        lot::leave(&buyer, pin(), addr(&@0x41));
        lot::rotate(&next, pin(), addr(&@0x41));
        lot::rotate(&steward, pin(), addr(&@0x41));
        grant(&next, @0x62, 500000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun wrong_supplier(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        lot::order(&worker, pin(), addr(&@0x71), addr(&@0x41), 300000, 53, 45)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, seller=@0x42, worker=@0x61)]
    #[expected_failure(abort_code=4, location=institution::lot)]
    fun false_claim(fw: signer, issuer: signer, reg: signer, steward: signer,
        buyer: signer, seller: signer, worker: signer) {
        start(&fw, &issuer, &reg, &steward, &buyer, &seller);
        order(&worker, @0x71, 400000);
        lot::deliver(&seller, pin(), addr(&@0x71), 2);
        lot::consume(&buyer, pin(), addr(&@0x71))
    }
}
