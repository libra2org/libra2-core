// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
/// An isolated chain-4 workshop. No named commercial seat at formation.
module institution::lot {
    use std::signer::address_of;
    use std::vector;
    use libra2_std::from_bcs;
    use libra2_framework::chain_id;
    use libra2_framework::event;
    use libra2_framework::timestamp::now_seconds;
    use libra2_framework::libra2_account;
    use libra2_framework::coin::{Self, Coin};
    use libra2_framework::libra2_coin::Libra2Coin;

    const AUTH: u64 = 1;
    const STATE: u64 = 2;
    const FUNDS: u64 = 3;
    const DATA: u64 = 4;
    const TIME: u64 = 5;
    const LIMIT: u64 = 6;

    struct Member has store, copy, drop {
        who: address, key: vector<u8>, role: u64, generation: u64,
        active: bool, pending: bool, credit: u64, until: u64, granted: u64
    }
    struct Job has store, copy, drop {
        id: vector<u8>, payer: address, seller: address, terms: vector<u8>,
        service: u64, a: u64, b: u64, price: u64, expires: u64, code: u64, state: u64,
        buyer_generation: u64, seller_generation: u64
    }
    struct Market has key {
        pin: vector<u8>, charter: vector<u8>, registrar: address, steward: address,
        members: vector<Member>, jobs: vector<Job>, vault: Coin<Libra2Coin>,
        reserve: Coin<Libra2Coin>, claim: Coin<Libra2Coin>, bonds: Coin<Libra2Coin>,
        escrow: u64, allocated: u64, charges: u64
    }
    #[event]
    struct Membership has drop, store { who: address, generation: u64, active: bool }

    fun valid(x: &vector<u8>) { assert!(vector::length(x) == 32, DATA) }
    inline fun checked(pin: vector<u8>): &mut Market {
        let m = borrow_global_mut<Market>(@institution);
        assert!(pin == m.pin, AUTH);
        m
    }
    fun member(m: &Market, who: address): u64 {
        let i = 0;
        while (i < vector::length(&m.members)) {
            if (vector::borrow(&m.members, i).who == who) return i;
            i = i + 1
        };
        abort AUTH
    }
    fun job(m: &Market, id: vector<u8>): u64 {
        let i = 0;
        while (i < vector::length(&m.jobs)) {
            if (vector::borrow(&m.jobs, i).id == id) return i;
            i = i + 1
        };
        abort STATE
    }
    fun report(x: &Member) {
        event::emit(Membership { who: x.who, generation: x.generation, active: x.active })
    }
    fun unique(m: &Market, k: &vector<u8>) {
        valid(k);
        let i = 0;
        while (i < vector::length(&m.members)) {
            assert!(&vector::borrow(&m.members, i).key != k, AUTH);
            i = i + 1
        }
    }

    public entry fun form(s: &signer, pin: vector<u8>, charter: vector<u8>, reg: vector<u8>, admin: vector<u8>) {
        assert!(chain_id::get() == 4 && address_of(s) == @institution, AUTH);
        valid(&pin); valid(&charter);
        let registrar = from_bcs::to_address(reg);
        let steward = from_bcs::to_address(admin);
        assert!(registrar != steward && registrar != @institution && steward != @institution, AUTH);
        move_to(s, Market { pin, charter, registrar, steward, members: vector[], jobs: vector[],
            vault: coin::zero(), reserve: coin::withdraw(s, 4000000), claim: coin::withdraw(s, 240000),
            bonds: coin::zero(), escrow: 0, allocated: 0, charges: 0 })
    }
    /// One lifetime allowance per native account. Occupied seats and historical entries are separately capped.
    public entry fun permit(s: &signer, p: vector<u8>, addr: vector<u8>, key: vector<u8>, role: u64, until: u64) acquires Market {
        let m = checked(p);
        let who = from_bcs::to_address(addr);
        assert!(address_of(s) == m.registrar && role >= 1 && role <= 3, AUTH);
        assert!(who != @0 && who != @institution && who != m.registrar && who != m.steward, AUTH);
        assert!(until > now_seconds() && until <= now_seconds() + 3600, TIME);
        unique(m, &key);
        let i = 0;
        let count = 0;
        while (i < vector::length(&m.members)) {
            let x = vector::borrow(&m.members, i);
            assert!(x.who != who, AUTH);
            if ((x.active || x.pending) && x.until >= now_seconds()) count = count + 1;
            i = i + 1
        };
        assert!(count < 12 && i < 20, LIMIT);
        libra2_account::transfer(s, who, 3500000);
        vector::push_back(&mut m.members, Member { who, key, role, generation: 1, active: false,
            pending: true, credit: 0, until, granted: 0 });
        report(vector::borrow(&m.members, i))
    }
    public entry fun join(s: &signer, p: vector<u8>, k: vector<u8>) acquires Market {
        let m = checked(p);
        let i = member(m, address_of(s));
        let x = vector::borrow_mut(&mut m.members, i);
        assert!(x.pending && x.key == k && x.until >= now_seconds(), AUTH);
        x.active = true; x.pending = false;
        report(x)
    }
    /// Only the steward may supply opening capital, once per designated buyer.
    public entry fun grant(s: &signer, p: vector<u8>, addr: vector<u8>, amount: u64) acquires Market {
        let m = checked(p);
        assert!(address_of(s) == m.steward && amount > 0 && amount <= 12000000, AUTH);
        let i = member(m, from_bcs::to_address(addr));
        let x = vector::borrow_mut(&mut m.members, i);
        assert!(x.role == 1 && x.granted == 0 && x.active && x.until >= now_seconds(), AUTH);
        x.credit = x.credit + amount;
        x.granted = amount;
        m.allocated = m.allocated + amount;
        assert!(m.allocated <= 36000000, LIMIT);
        coin::merge(&mut m.vault, coin::withdraw(s, amount))
    }
    public entry fun rotate(s: &signer, p: vector<u8>, generation: u64, next: vector<u8>) acquires Market {
        let m = checked(p);
        unique(m, &next);
        let i = member(m, address_of(s));
        let x = vector::borrow_mut(&mut m.members, i);
        assert!(x.active && x.generation == generation && x.until >= now_seconds(), AUTH);
        x.key = next; x.generation = generation + 1; report(x)
    }
    fun retire(m: &mut Market, who: address) {
        let i = member(m, who);
        let x = vector::borrow_mut(&mut m.members, i);
        assert!(x.active || x.pending, STATE);
        x.active = false; x.pending = false; x.generation = x.generation + 1;
        report(x)
    }
    public entry fun suspend(s: &signer, p: vector<u8>, addr: vector<u8>) acquires Market {
        let m = checked(p);
        assert!(address_of(s) == m.steward, AUTH);
        retire(m, from_bcs::to_address(addr))
    }
    public entry fun leave(s: &signer, p: vector<u8>) acquires Market {
        retire(checked(p), address_of(s))
    }
    public entry fun withdraw(s: &signer, p: vector<u8>, n: u64) acquires Market {
        let m = checked(p);
        let who = address_of(s);
        let i = member(m, who);
        let x = vector::borrow_mut(&mut m.members, i);
        assert!(n > 0 && n <= x.credit, FUNDS);
        x.credit = x.credit - n;
        coin::deposit(who, coin::extract(&mut m.vault, n))
    }
    public entry fun order(s: &signer, p: vector<u8>, id: vector<u8>, addr: vector<u8>, terms: vector<u8>,
                           service: u64, a: u64, b: u64, price: u64) acquires Market {
        let m = checked(p);
        valid(&id); valid(&terms);
        let payer = address_of(s);
        let seller = from_bcs::to_address(addr);
        assert!(payer != seller && (service == 1 || service == 2), AUTH);
        assert!(a >= 10 && b >= 10 && a <= 89 && b <= 89 && price >= 120000 && price <= 650000, DATA);
        let i = member(m, payer);
        let j = member(m, seller);
        let x = *vector::borrow(&m.members, i);
        let y = *vector::borrow(&m.members, j);
        let expires = now_seconds() + 180;
        assert!(x.active && y.active && x.role != 2 && y.role != 1 && x.until > expires && y.until > expires, AUTH);
        assert!(x.credit >= price && coin::value(&m.reserve) >= 3200000 + price/8, FUNDS);
        let n = 0;
        let busy = 0;
        while (n < vector::length(&m.jobs)) {
            let r = vector::borrow(&m.jobs, n);
            assert!(r.id != id, STATE);
            if (r.seller == seller && r.state != 3 && r.state != 4) busy = busy + 1;
            n = n + 1
        };
        assert!(n < 64 && busy < 3, LIMIT);
        vector::borrow_mut(&mut m.members, i).credit = x.credit - price;
        m.escrow = m.escrow + price;
        coin::merge(&mut m.bonds, coin::extract(&mut m.reserve, price/8));
        vector::push_back(&mut m.jobs, Job { id, payer, seller, terms, service, a, b, price, expires, code: 0, state: 1,
            buyer_generation: x.generation, seller_generation: y.generation })
    }
    /// Settlement-only operations still require the original economic principal.
    public entry fun deliver(s: &signer, p: vector<u8>, id: vector<u8>, terms: vector<u8>, code: u64) acquires Market {
        let m = checked(p);
        let i = job(m, id);
        let r = vector::borrow_mut(&mut m.jobs, i);
        assert!(address_of(s) == r.seller && r.terms == terms && r.state == 1, AUTH);
        assert!(now_seconds() <= r.expires, TIME);
        assert!(code == (if (r.a + r.b + 2 <= 100) 1 else 2), DATA);
        r.code = code; r.state = 2
    }
    fun finish(m: &mut Market, n: u64, pay: bool) {
        let r = *vector::borrow(&m.jobs, n);
        let recipient = if (pay) r.seller else r.payer;
        let fee = if (pay) 10000 else 0;
        let i = member(m, recipient);
        let x = vector::borrow_mut(&mut m.members, i);
        x.credit = x.credit + r.price - fee;
        m.escrow = m.escrow - r.price;
        coin::merge(&mut m.reserve, coin::extract(&mut m.bonds, r.price/8));
        vector::borrow_mut(&mut m.jobs, n).state = if (pay) 3 else 4;
        if (pay) {
            coin::deposit(m.registrar, coin::extract(&mut m.vault, 5000));
            coin::deposit(m.steward, coin::extract(&mut m.vault, 5000));
            m.charges = m.charges + fee
        }
    }
    public entry fun consume(s: &signer, p: vector<u8>, id: vector<u8>, terms: vector<u8>, code: u64) acquires Market {
        let m = checked(p);
        let i = job(m, id);
        let r = vector::borrow(&m.jobs, i);
        assert!(r.state == 2 && address_of(s) == r.payer && r.terms == terms && r.code == code, AUTH);
        finish(m, i, true)
    }
    public entry fun refund(_s: &signer, p: vector<u8>, id: vector<u8>) acquires Market {
        let m = checked(p);
        let i = job(m, id);
        let r = vector::borrow(&m.jobs, i);
        assert!(r.state == 1 && now_seconds() > r.expires, TIME);
        finish(m, i, false)
    }
    public entry fun hold(s: &signer, p: vector<u8>, id: vector<u8>) acquires Market {
        let m = checked(p);
        let i = job(m, id);
        let r = vector::borrow_mut(&mut m.jobs, i);
        assert!(r.state == 2 && r.payer == address_of(s), AUTH);
        r.state = 5
    }
    public entry fun resolve(s: &signer, p: vector<u8>, id: vector<u8>) acquires Market {
        let m = checked(p);
        let i = job(m, id);
        let r = vector::borrow_mut(&mut m.jobs, i);
        assert!(r.state == 5 && m.steward == address_of(s), AUTH);
        r.state = 2
    }

    #[test_only]
    fun fixture(root: &signer, fw: &signer) {
        libra2_framework::timestamp::set_time_has_started_for_testing(fw);
        let pin = std::bcs::to_bytes(&@institution);
        let members = vector[Member {who: @0x41, key: std::bcs::to_bytes(&@0x41), role: 3,
            generation: 1, active: true, pending: false, credit: 0, until: 3600, granted: 0}];
        move_to(root, Market { pin, charter: pin, registrar: @0x42, steward: @0x43, members,
            jobs: vector[], vault: coin::zero(), reserve: coin::zero(), claim: coin::zero(),
            bonds: coin::zero(), escrow: 0, allocated: 0, charges: 0 })
    }
    #[test(root=@institution, fw=@0x1, actor=@0x41)]
    fun rotate_then_exit(root: signer, fw: signer, actor: signer) acquires Market {
        fixture(&root, &fw);
        let p = std::bcs::to_bytes(&@institution);
        rotate(&actor, p, 1, std::bcs::to_bytes(&@0x50));
        leave(&actor, p);
        let x = vector::borrow(&borrow_global<Market>(@institution).members, 0);
        assert!(x.generation == 3 && !x.active && x.credit == 0 && x.role == 3, STATE)
    }
    #[test(root=@institution, fw=@0x1, actor=@0x41)]
    #[expected_failure(abort_code = AUTH, location = Self)]
    fun reject_stale_generation(root: signer, fw: signer, actor: signer) acquires Market {
        fixture(&root, &fw);
        let p = std::bcs::to_bytes(&@institution);
        rotate(&actor, p, 1, std::bcs::to_bytes(&@0x50));
        rotate(&actor, p, 1, std::bcs::to_bytes(&@0x51))
    }
    #[test(root=@institution, fw=@0x1, actor=@0x43)]
    #[expected_failure(abort_code = AUTH, location = Self)]
    fun no_opening_credit_for_entrant(root: signer, fw: signer, actor: signer) acquires Market {
        fixture(&root, &fw);
        grant(&actor, std::bcs::to_bytes(&@institution), std::bcs::to_bytes(&@0x41), 1)
    }
    #[test(root=@institution, fw=@0x1, actor=@0x41)]
    #[expected_failure(abort_code = AUTH, location = Self)]
    fun deny_cross_pin(root: signer, fw: signer, actor: signer) acquires Market {
        fixture(&root, &fw);
        leave(&actor, std::bcs::to_bytes(&@0x55))
    }
    #[test(root=@institution, fw=@0x1, actor=@0x41)]
    #[expected_failure(abort_code = AUTH, location = Self)]
    fun no_self_appointment(root: signer, fw: signer, actor: signer) acquires Market {
        fixture(&root, &fw);
        suspend(&actor, std::bcs::to_bytes(&@institution), std::bcs::to_bytes(&@0x41))
    }
}
