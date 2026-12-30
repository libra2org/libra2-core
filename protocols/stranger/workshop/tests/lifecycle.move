// SPDX-License-Identifier: Apache-2.0
#[test_only]
module institution::lifecycle_tests {
    use std::bcs::to_bytes;
    use libra2_framework::chain_id;
    use libra2_framework::coin;
    use libra2_framework::libra2_coin::{Self, Libra2Coin};
    use libra2_framework::libra2_account;
    use libra2_framework::timestamp;
    use institution::lot;

    fun pin(): vector<u8> { to_bytes(&@institution) }

    fun offices(fw: &signer, publisher: &signer) {
        chain_id::initialize_for_test(fw, 4);
        timestamp::set_time_has_started_for_testing(fw);
        let (burn, mint) = libra2_coin::initialize_for_test(fw);
        libra2_account::create_account(@institution);
        libra2_account::create_account(@0x31);
        libra2_account::create_account(@0x32);
        coin::deposit(@institution, coin::mint(4240000, &mint));
        coin::deposit(@0x31, coin::mint(70000000, &mint));
        coin::deposit(@0x32, coin::mint(12000000, &mint));
        coin::destroy_burn_cap(burn);
        coin::destroy_mint_cap(mint);
        lot::form(publisher, pin(), pin(), to_bytes(&@0x31), to_bytes(&@0x32))
    }

    fun start(fw: &signer, publisher: &signer, reg: &signer, steward: &signer,
              buyer: &signer, vendor: &signer) {
        offices(fw, publisher);
        lot::permit(reg, pin(), to_bytes(&@0x41), to_bytes(&@0x51), 1, 1800);
        lot::permit(reg, pin(), to_bytes(&@0x42), to_bytes(&@0x52), 2, 1800);
        lot::join(buyer, pin(), to_bytes(&@0x51));
        lot::join(vendor, pin(), to_bytes(&@0x52));
        lot::grant(steward, pin(), to_bytes(&@0x41), 900000);
        lot::order(buyer, pin(), to_bytes(&@0x61), to_bytes(&@0x42), pin(), 1, 53, 45, 220000)
    }

    #[test(fw=@0x1, publisher=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, vendor=@0x42)]
    fun rotation_suspension_exit_and_dispute(fw: signer, publisher: signer, reg: signer,
                                            steward: signer, buyer: signer, vendor: signer) {
        start(&fw, &publisher, &reg, &steward, &buyer, &vendor);
        lot::rotate(&vendor, pin(), 1, to_bytes(&@0x72));
        lot::suspend(&steward, pin(), to_bytes(&@0x42));
        lot::deliver(&vendor, pin(), to_bytes(&@0x61), pin(), 1);
        lot::hold(&buyer, pin(), to_bytes(&@0x61));
        lot::leave(&buyer, pin());
        lot::resolve(&steward, pin(), to_bytes(&@0x61));
        lot::consume(&buyer, pin(), to_bytes(&@0x61), pin(), 1);
        lot::withdraw(&vendor, pin(), 210000);
        lot::withdraw(&buyer, pin(), 680000);
        assert!(coin::balance<Libra2Coin>(@0x42) == 3710000, 100);
        assert!(coin::balance<Libra2Coin>(@0x41) == 4180000, 101);
        assert!(coin::balance<Libra2Coin>(@0x32) == 11105000, 102)
    }

    #[test(fw=@0x1, publisher=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, vendor=@0x42, relay=@0x99)]
    fun refund_without_parties(fw: signer, publisher: signer, reg: signer, steward: signer,
                              buyer: signer, vendor: signer, relay: signer) {
        start(&fw, &publisher, &reg, &steward, &buyer, &vendor);
        lot::leave(&buyer, pin());
        lot::leave(&vendor, pin());
        timestamp::fast_forward_seconds(181);
        lot::refund(&relay, pin(), to_bytes(&@0x61));
        lot::withdraw(&buyer, pin(), 900000);
        assert!(coin::balance<Libra2Coin>(@0x41) == 4400000, 103)
    }

    #[test(fw=@0x1, publisher=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, vendor=@0x42)]
    #[expected_failure(abort_code=4, location=institution::lot)]
    fun wrong_output(fw: signer, publisher: signer, reg: signer, steward: signer,
                     buyer: signer, vendor: signer) {
        start(&fw, &publisher, &reg, &steward, &buyer, &vendor);
        lot::deliver(&vendor, pin(), to_bytes(&@0x61), pin(), 2)
    }

    #[test(fw=@0x1, publisher=@institution, reg=@0x31, steward=@0x32, buyer=@0x41, vendor=@0x42)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun duplicate_payment(fw: signer, publisher: signer, reg: signer, steward: signer,
                          buyer: signer, vendor: signer) {
        start(&fw, &publisher, &reg, &steward, &buyer, &vendor);
        lot::deliver(&vendor, pin(), to_bytes(&@0x61), pin(), 1);
        lot::consume(&buyer, pin(), to_bytes(&@0x61), pin(), 1);
        lot::consume(&buyer, pin(), to_bytes(&@0x61), pin(), 1)
    }

    #[test(fw=@0x1, publisher=@institution, reg=@0x31, buyer=@0x41)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun expired_permit(fw: signer, publisher: signer, reg: signer, buyer: signer) {
        offices(&fw, &publisher);
        lot::permit(&reg, pin(), to_bytes(&@0x41), to_bytes(&@0x51), 1, 20);
        timestamp::fast_forward_seconds(21);
        lot::join(&buyer, pin(), to_bytes(&@0x51))
    }

    #[test(fw=@0x1, publisher=@institution, reg=@0x31)]
    #[expected_failure(abort_code=6, location=institution::lot)]
    fun capacity_exhaustion(fw: signer, publisher: signer, reg: signer) {
        offices(&fw, &publisher);
        let i = 0u256;
        while (i < 13) {
            let who = to_bytes(&(i + 100));
            lot::permit(&reg, pin(), who, to_bytes(&(i + 200)), 2, 40);
            i = i + 1
        }
    }

    #[test(fw=@0x1, publisher=@institution, reg=@0x31, next=@0x81)]
    fun reuse_expired_seat_without_inheritance(fw: signer, publisher: signer, reg: signer, next: signer) {
        offices(&fw, &publisher);
        let i = 0u256;
        while (i < 12) {
            lot::permit(&reg, pin(), to_bytes(&(i + 100)), to_bytes(&(i + 200)), 2, 40);
            i = i + 1
        };
        timestamp::fast_forward_seconds(41);
        lot::permit(&reg, pin(), to_bytes(&@0x81), to_bytes(&@0x82), 1, 120);
        lot::join(&next, pin(), to_bytes(&@0x82));
        assert!(coin::balance<Libra2Coin>(@0x81) == 3500000, 104)
    }
}
