// SPDX-License-Identifier: Apache-2.0
#[test_only]
module institution::industry_tests {
    use std::bcs::to_bytes as addr;
    use libra2_framework::chain_id;
    use libra2_framework::coin;
    use libra2_framework::libra2_coin::{Self, Libra2Coin};
    use libra2_framework::libra2_account;
    use libra2_framework::timestamp;
    use institution::lot;

    fun pin(): vector<u8> { addr(&@institution) }

    fun start(fw: &signer, issuer: &signer, reg: &signer, steward: &signer,
              buyer: &signer, seller: &signer, finisher: &signer) {
        chain_id::initialize_for_test(fw, 4);
        timestamp::set_time_has_started_for_testing(fw);
        let (burn, mint) = libra2_coin::initialize_for_test(fw);
        libra2_account::create_account(@institution);
        libra2_account::create_account(@0x31);
        libra2_account::create_account(@0x32);
        libra2_account::create_account(@0x41);
        libra2_account::create_account(@0x42);
        libra2_account::create_account(@0x43);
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
        lot::permit(reg, pin(), addr(&@0x43));
        lot::permit(steward, pin(), addr(&@0x43));
        lot::join(buyer, pin(), addr(&@0x51), 12000000, 1, 0, 0);
        lot::join(seller, pin(), addr(&@0x52), 0, 2, 360000, 300000);
        lot::join(finisher, pin(), addr(&@0x53), 0, 3, 200000, 0);
        offer(buyer, @0x41, @0x61, @0x42);
        offer(seller, @0x42, @0x62, @0x43);
    }

    fun offer(s: &signer, root: address, worker: address, provider: address) {
        lot::grant(s, pin(), addr(&root), addr(&worker), addr(&provider), 1000000, 600)
    }

    fun cut(s: &signer, id: address, lot_no: u64) {
        lot::order(s, pin(), addr(&id), addr(&@0x42), 360000, 52, 40, addr(&@0), lot_no)
    }

    fun blanks(buyer: &signer, seller: &signer, worker: &signer) {
        cut(worker, @0x71, 0);
        lot::deliver(seller, pin(), addr(&@0x71), 54, 44);
        lot::consume(buyer, pin(), addr(&@0x71))
    }

    fun commission(s: &signer, id: address) {
        lot::order(s, pin(), addr(&id), addr(&@0x43), 200000, 52, 40, addr(&@0x71), 0)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    fun second_invoice(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        blanks(&customer, &prime, &first);
        commission(&second, @0x72);
        lot::deliver(&shop, pin(), addr(&@0x72), 52, 40);
        lot::consume(&prime, pin(), addr(&@0x72));
        lot::order(&first, pin(), addr(&@0x73), addr(&@0x42), 300000, 52, 40, addr(&@0x72), 0);
        lot::deliver(&prime, pin(), addr(&@0x73), 52, 92);
        lot::consume(&customer, pin(), addr(&@0x73));
        lot::withdraw(&customer, pin(), addr(&@0x41), 11340000);
        lot::withdraw(&prime, pin(), addr(&@0x42), 380000);
        lot::withdraw(&shop, pin(), addr(&@0x43), 160000);
        assert!(coin::balance<Libra2Coin>(@0x42) == 380000, 101);
        assert!(coin::balance<Libra2Coin>(@0x31) == 90000, 102);
        assert!(coin::balance<Libra2Coin>(@0x32) == 30000, 103)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=4, location=institution::lot)]
    fun lot_reuse(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        blanks(&customer, &prime, &first);
        cut(&first, @0x72, 0)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=4, location=institution::lot)]
    fun competing_custody(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        blanks(&customer, &prime, &first);
        // Give the prime enough proceeds for two simultaneous commissions.
        cut(&first, @0x74, 1);
        lot::deliver(&prime, pin(), addr(&@0x74), 54, 44);
        lot::consume(&customer, pin(), addr(&@0x74));
        commission(&second, @0x72);
        commission(&second, @0x73)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    fun replacement_after_timeout(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        blanks(&customer, &prime, &first);
        commission(&second, @0x72);
        timestamp::fast_forward_seconds(41);
        lot::refund(&reg, pin(), addr(&@0x72));
        commission(&second, @0x73);
        lot::deliver(&shop, pin(), addr(&@0x73), 52, 40);
        timestamp::fast_forward_seconds(18);
        lot::resolve(&reg, pin(), addr(&@0x73));
        lot::withdraw(&shop, pin(), addr(&@0x43), 160000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=4, location=institution::lot)]
    fun scrap_never_restored(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        cut(&first, @0x71, 0);
        lot::deliver(&prime, pin(), addr(&@0x71), 43, 44);
        lot::hold(&customer, pin(), addr(&@0x71));
        lot::resolve(&reg, pin(), addr(&@0x71));
        cut(&first, @0x72, 0)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=4, location=institution::lot)]
    fun inconsistent_witness(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        cut(&first,@0x71,0);
        lot::deliver(&prime,pin(),addr(&@0x71),54,43);
        lot::consume(&customer,pin(),addr(&@0x71))
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=2, location=institution::lot)]
    fun price_substitution(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        lot::order(&first,pin(),addr(&@0x71),addr(&@0x42),300000,52,40,addr(&@0),0)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=4, location=institution::lot)]
    fun mismatched_geometry(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        blanks(&customer, &prime, &first);
        lot::order(&second,pin(),addr(&@0x72),addr(&@0x43),200000,51,41,addr(&@0x71),0)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=6, location=institution::lot)]
    fun unearned_input(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        commission(&second,@0x72)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun worker_must_consent(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        cut(&first,@0x71,0)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43)]
    fun offer_cannot_bind_unwilling_key(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        lot::permit(&reg, pin(), addr(&@0x61));
        lot::permit(&reg, pin(), addr(&@0x51))
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61)]
    #[expected_failure(abort_code=5, location=institution::lot)]
    fun expired_offer(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        timestamp::fast_forward_seconds(601);
        offer(&first,@0x41,@0x61,@0x42)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun wrong_successor(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        lot::rotate(&prime,pin(),addr(&@0x41))
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62, next=@0x51)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun only_ratified_successor_can_spend(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer, next: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        lot::rotate(&next,pin(),addr(&@0x41));
        lot::rotate(&next,pin(),addr(&@0x41));
        lot::rotate(&steward,pin(),addr(&@0x41));
        cut(&first,@0x71,0)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun retirement(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        lot::leave(&customer,pin(),addr(&@0x41));
        cut(&first,@0x71,0)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=3, location=institution::lot)]
    fun gross_after_refunds(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        cut(&first,@0x71,0);
        cut(&first,@0x72,1);
        timestamp::fast_forward_seconds(41);
        lot::refund(&reg,pin(),addr(&@0x71));
        lot::refund(&reg,pin(),addr(&@0x72));
        cut(&first,@0x73,2)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=5, location=institution::lot)]
    fun same_deadline_refund(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        cut(&first,@0x71,0);
        timestamp::fast_forward_seconds(40);
        lot::refund(&reg,pin(),addr(&@0x71))
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=5, location=institution::lot)]
    fun double_keeper(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        cut(&first,@0x71,0);
        timestamp::fast_forward_seconds(41);
        lot::refund(&reg,pin(),addr(&@0x71));
        lot::refund(&steward,pin(),addr(&@0x71))
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, second=@0x62)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun foreign_pin(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first, @0x41, @0x61, @0x42);
        offer(&second, @0x42, @0x62, @0x43);
        lot::leave(&customer,addr(&@0x999),addr(&@0x41))
    }

    fun customer_alias(root: &signer, worker: &signer, id: address, key: address, recovery: address,
        reg: &signer, steward: &signer, source: &signer) {
        libra2_account::create_account(id);
        // Existing test currency, not a second mint or grant of authority.
        lot::withdraw(source, pin(), addr(&@0x41), 1000000);
        coin::transfer<Libra2Coin>(source, id, 1000000);
        lot::permit(reg, pin(), addr(&id));
        lot::permit(steward, pin(), addr(&id));
        lot::join(root, pin(), addr(&recovery), 1000000, 1, 0, 0);
        offer(root, id, key, @0x42);
        offer(worker, id, key, @0x42)
    }

    fun two_timeouts(w: &signer, keeper: &signer, a: address, b: address) {
        cut(w,a,0);
        cut(w,b,1);
        timestamp::fast_forward_seconds(41);
        lot::refund(keeper,pin(),addr(&a));
        lot::refund(keeper,pin(),addr(&b));
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61,
      a=@0x81,b=@0x82,c=@0x83,d=@0x84,u=@0x91,v=@0x92,w=@0x93,x=@0x94)]
    #[expected_failure(abort_code=7, location=institution::lot)]
    fun aliases_cannot_reset_parent(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, a: signer,b: signer,c: signer,d: signer,
        u: signer,v: signer,w: signer,x: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first,@0x41,@0x61,@0x42);
        two_timeouts(&first,&reg,@0xa1,@0xa2);
        customer_alias(&a,&u,@0x81,@0x91,@0xb1,&reg,&steward,&customer);
        two_timeouts(&u,&reg,@0xa3,@0xa4);
        lot::leave(&a,pin(),addr(&@0x81));
        customer_alias(&b,&v,@0x82,@0x92,@0xb2,&reg,&steward,&customer);
        two_timeouts(&v,&reg,@0xa5,@0xa6);
        customer_alias(&c,&w,@0x83,@0x93,@0xb3,&reg,&steward,&customer);
        two_timeouts(&w,&reg,@0xa7,@0xa8);
        customer_alias(&d,&x,@0x84,@0x94,@0xb4,&reg,&steward,&customer);
        // Each root individually qualifies. Eight refunds consumed 2,880,000.
        cut(&x,@0xa9,0)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43,
      first=@0x61,second=@0x62,next=@0x51,new_worker=@0x66)]
    fun successor_finishes_existing_input(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer,second: signer,next: signer,new_worker: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first,@0x41,@0x61,@0x42);
        offer(&second,@0x42,@0x62,@0x43);
        lot::rotate(&next,pin(),addr(&@0x41));
        blanks(&customer,&prime,&first);
        // Original controller and worker make no further calls.
        lot::rotate(&next,pin(),addr(&@0x41));
        lot::rotate(&steward,pin(),addr(&@0x41));
        commission(&second,@0x72);
        lot::deliver(&shop,pin(),addr(&@0x72),52,40);
        lot::consume(&prime,pin(),addr(&@0x72));
        offer(&next,@0x41,@0x66,@0x42);
        offer(&new_worker,@0x41,@0x66,@0x42);
        lot::order(&new_worker,pin(),addr(&@0x73),addr(&@0x42),300000,52,40,addr(&@0x72),0);
        lot::deliver(&prime,pin(),addr(&@0x73),52,92);
        lot::consume(&next,pin(),addr(&@0x73));
        lot::withdraw(&next,pin(),addr(&@0x41),11340000);
        assert!(coin::balance<Libra2Coin>(@0x51)==11340000,104)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61)]
    #[expected_failure(abort_code=5, location=institution::lot)]
    fun late_worker_cannot_accept(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        timestamp::fast_forward_seconds(600);
        offer(&first,@0x41,@0x61,@0x42)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun office_cannot_work(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&customer,@0x41,@0x31,@0x42)
    }

    // No off-chain success, including a correct but lost blank, authorizes pay.
    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61)]
    fun missing_before_delivery(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first,@0x41,@0x61,@0x42);
        cut(&first,@0x71,0);
        // The supplier computes both blanks but loses the artifact before publication.
        let lost = vector[52u64 + 2, 40u64 + 4];
        assert!(lost == vector[54,44], 105);
        timestamp::fast_forward_seconds(41);
        lot::refund(&steward,pin(),addr(&@0x71));
        lot::withdraw(&customer,pin(),addr(&@0x41),12000000);
        assert!(coin::balance<Libra2Coin>(@0x41) == 12000000, 106);
        assert!(coin::balance<Libra2Coin>(@0x31) == 0, 107);
        assert!(coin::balance<Libra2Coin>(@0x32) == 0, 108)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61)]
    fun missing_private_copy_after_delivery(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first,@0x41,@0x61,@0x42);
        cut(&first,@0x71,0);
        timestamp::fast_forward_seconds(40);
        lot::deliver(&prime,pin(),addr(&@0x71),54,44);
        // Neither firm is available for review. The public witness is sufficient.
        timestamp::fast_forward_seconds(18);
        lot::resolve(&reg,pin(),addr(&@0x71));
        lot::withdraw(&prime,pin(),addr(&@0x42),320000);
        lot::withdraw(&customer,pin(),addr(&@0x41),11640000);
        assert!(coin::balance<Libra2Coin>(@0x42) == 320000, 109);
        assert!(coin::balance<Libra2Coin>(@0x31) == 30000, 110);
        assert!(coin::balance<Libra2Coin>(@0x32) == 10000, 111)
    }

    fun replace_prime(next: &signer, steward: &signer) {
        lot::rotate(next,pin(),addr(&@0x42));
        lot::rotate(next,pin(),addr(&@0x42));
        lot::rotate(steward,pin(),addr(&@0x42))
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43,
      first=@0x61,second=@0x62,next=@0x52)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun former_prime_worker(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, second: signer, next: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first,@0x41,@0x61,@0x42);
        offer(&second,@0x42,@0x62,@0x43);
        blanks(&customer,&prime,&first);
        replace_prime(&next,&steward);
        commission(&second,@0x72)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43,
      first=@0x61,next=@0x52)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun former_prime_cannot_claim(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, next: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first,@0x41,@0x61,@0x42);
        cut(&first,@0x71,0);
        replace_prime(&next,&steward);
        lot::deliver(&prime,pin(),addr(&@0x71),54,44)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43,
      first=@0x61,next=@0x51,fresh=@0x67)]
    #[expected_failure(abort_code=3, location=institution::lot)]
    fun fresh_worker_inherits_exhaustion(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, next: signer, fresh: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        offer(&first,@0x41,@0x61,@0x42);
        two_timeouts(&first,&reg,@0x71,@0x72);
        lot::rotate(&next,pin(),addr(&@0x41));
        lot::rotate(&next,pin(),addr(&@0x41));
        lot::rotate(&steward,pin(),addr(&@0x41));
        offer(&next,@0x41,@0x67,@0x42);
        offer(&fresh,@0x41,@0x67,@0x42);
        // 12,000,000 cash and an unused grant, but only 280,000 authority.
        cut(&fresh,@0x73,2)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    fun continuity_claim(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        lot::backed(&first, pin(), addr(&@0x71), addr(&@0x42), 360000, 52, 40, addr(&@0x91), 360000);
        lot::deliver(&prime, pin(), addr(&@0x71), 54, 44);
        timestamp::fast_forward_seconds(18);
        lot::resolve(&k, pin(), addr(&@0x71));
        lot::collect(&k, pin());
        assert!(coin::balance<Libra2Coin>(@0x91) == 60000, 109)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    #[expected_failure(abort_code=6, location=institution::lot)]
    fun continuity_once(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        lot::backed(&first, pin(), addr(&@0x71), addr(&@0x42), 360000, 52, 40, addr(&@0x91), 360000);
        lot::deliver(&prime, pin(), addr(&@0x71), 54, 44);
        timestamp::fast_forward_seconds(18);
        lot::resolve(&k, pin(), addr(&@0x71));
        lot::collect(&k, pin());
        lot::collect(&k, pin())
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    #[expected_failure(abort_code=4, location=institution::lot)]
    fun continuity_race(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        lot::backed(&first, pin(), addr(&@0x71), addr(&@0x42), 360000, 52, 40, addr(&@0x91), 360000);
        lot::deliver(&prime, pin(), addr(&@0x71), 54, 44);
        timestamp::fast_forward_seconds(18);
        lot::resolve(&k, pin(), addr(&@0x71));
        lot::resolve(&k, pin(), addr(&@0x71))
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    fun continuity_uncensorable(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        lot::backed(&first, pin(), addr(&@0x71), addr(&@0x42), 360000, 52, 40, addr(&@0x91), 360000);
        timestamp::fast_forward_seconds(41);
        lot::refund(&backup, pin(), addr(&@0x71));
        lot::withdraw(&customer, pin(), addr(&@0x41), 12000000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    fun continuity_fixed(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        lot::backed(&first, pin(), addr(&@0x71), addr(&@0x42), 360000, 52, 40, addr(&@0), 360000);
        timestamp::fast_forward_seconds(41);
        lot::refund(&backup, pin(), addr(&@0x71));
        lot::collect(&backup, pin())
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    fun continuity_fallback(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        lot::backed(&first, pin(), addr(&@0x71), addr(&@0x42), 360000, 52, 40, addr(&@0x91), 360000);
        timestamp::fast_forward_seconds(53);
        lot::refund(&backup, pin(), addr(&@0x71));
        lot::collect(&backup, pin());
        lot::withdraw(&customer, pin(), addr(&@0x41), 11940000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    fun continuity_self(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        lot::backed(&first, pin(), addr(&@0x71), addr(&@0x42), 360000, 52, 40, addr(&@0x91), 360000);
        lot::deliver(&prime, pin(), addr(&@0x71), 54, 44);
        lot::consume(&customer, pin(), addr(&@0x71));
        lot::withdraw(&customer, pin(), addr(&@0x41), 11640000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    #[expected_failure(abort_code=5, location=institution::lot)]
    fun continuity_stale(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        timestamp::fast_forward_seconds(61);
        lot::backed(&first, pin(), addr(&@0x71), addr(&@0x42), 360000, 52, 40, addr(&@0x91), 360000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    #[expected_failure(abort_code=2, location=institution::lot)]
    fun continuity_swapped(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        lot::backed(&first, pin(), addr(&@0x71), addr(&@0x42), 360000, 52, 40, addr(&@0x91), 360006)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    fun continuity_exact(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        lot::withdraw(&customer, pin(), addr(&@0x41), 11580000);
        lot::backed(&first, pin(), addr(&@0x71), addr(&@0x42), 360000, 52, 40, addr(&@0x91), 360000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    #[expected_failure(abort_code=6, location=institution::lot)]
    fun continuity_short(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        lot::withdraw(&customer, pin(), addr(&@0x41), 11580001);
        lot::backed(&first, pin(), addr(&@0x71), addr(&@0x42), 360000, 52, 40, addr(&@0x91), 360000)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    #[expected_failure(abort_code=1, location=institution::lot)]
    fun continuity_role_collision(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        lot::bid(&prime, pin(), 60000, 60)
    }

    #[test(fw=@0x1, issuer=@institution, reg=@0x31, steward=@0x32, customer=@0x41, prime=@0x42, shop=@0x43, first=@0x61, k=@0x91, backup=@0x92)]
    fun continuity_damage(fw: signer, issuer: signer, reg: signer, steward: signer,
        customer: signer, prime: signer, shop: signer, first: signer, k: signer, backup: signer) {
        start(&fw,&issuer,&reg,&steward,&customer,&prime,&shop);
        libra2_account::create_account(@0x91);
        libra2_account::create_account(@0x92);
        offer(&first, @0x41, @0x61, @0x42);
        lot::bid(&k, pin(), 60000, 60);
        lot::bid(&backup, pin(), 61000, 60);
        lot::backed(&first, pin(), addr(&@0x71), addr(&@0x42), 360000, 52, 40, addr(&@0x91), 360000);
        lot::deliver(&prime, pin(), addr(&@0x71), 50, 44);
        lot::hold(&customer, pin(), addr(&@0x71));
        lot::resolve(&k, pin(), addr(&@0x71));
        lot::collect(&k, pin());
        assert!(coin::balance<Libra2Coin>(@0x31) == 0, 115)
    }
}
