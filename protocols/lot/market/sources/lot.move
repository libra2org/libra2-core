// SPDX-License-Identifier: Apache-2.0
/// AgentExchange 2. Disposable chain 4. Each piece consumes 20 units plus one kerf.
/// A ledger lot is a bounded claim against an admitted supplier, never physical proof.
module institution::lot {
    use std::signer::address_of;
    use std::vector;
    use std::hash;
    use std::bcs;
    use libra2_framework::coin::{Self, Coin};
    use libra2_framework::libra2_coin::Libra2Coin;
    use libra2_framework::timestamp::now_seconds;
    use libra2_framework::chain_id;

    const AUTH: u64 = 1;
    const LIMIT: u64 = 2;
    const STALE: u64 = 3;
    const TIME: u64 = 4;
    const OPEN: u64 = 5;
    const QUALITY: u64 = 6;
    const REVIEW: u64 = 60000;
    const ADMIN: u64 = 20000;

    struct Wallet has store {
        owner: address, agent: address, revision: u64, ceiling: u64,
        reserve: u64, held: u64, spent: u64, cash: Coin<Libra2Coin>, active: bool
    }
    struct Member has store {
        owner: address, capacity: u64, active: bool, busy: bool
    }
    struct Stock has store {
        owner: address, source: vector<u8>, grade: u64, remaining: u64,
        revision: u64, rate: u64, locked: bool, retired: bool
    }
    // 1 reserved, 2 irreversible, 3 delivered, 4 verified, 5 paid,
    // 6 refunded, 7 disputed, 8 unknown after irreversible work.
    struct Job has store {
        lot: u64, stock_revision: u64, wallet: u64, mandate: u64,
        seller: address, consumer: address, terms: vector<u8>,
        count: u64, rate: u64, deadline: u64, stage: u64, units: u64,
        artifact: vector<u8>, receipt: vector<u8>, reviewer: address,
        challenge_until: u64, consumed: bool, escrow: Coin<Libra2Coin>
    }
    struct Market has key {
        domain: vector<u8>, primary: address, backup: address, enterprise: address,
        members: vector<Member>, stock: vector<Stock>, wallets: vector<Wallet>,
        jobs: vector<Job>, issued: u64, output: u64, kerf: u64, waste: u64
    }

    public entry fun init(a: &signer, domain: vector<u8>, primary: address, backup: address, enterprise: address) {
        assert!(chain_id::get() == 4 && address_of(a) == @institution && vector::length(&domain) == 32, AUTH);
        assert!(primary != backup && primary != enterprise && backup != enterprise &&
            primary != @0x0 && backup != @0x0 && enterprise != @0x0, AUTH);
        move_to(a, Market { domain, primary, backup, enterprise, members: vector[], stock: vector[],
            wallets: vector[], jobs: vector[], issued: 0, output: 0, kerf: 0, waste: 0 });
    }

    fun separate(m: &Market, who: address) {
        assert!(who != @0x0 && who != @institution && who != m.primary &&
            who != m.backup && who != m.enterprise, AUTH);
    }
    fun member(m: &Market, who: address): u64 {
        let i = 0;
        while (i < vector::length(&m.members)) {
            if (vector::borrow(&m.members, i).owner == who) return i;
            i += 1;
        };
        abort AUTH
    }
    public entry fun admit(a: &signer, who: address, capacity: u64) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        separate(m, who);
        assert!(address_of(a) == @institution && capacity > 0 && capacity <= 1000 &&
            vector::length(&m.members) < 16, AUTH);
        let i = 0;
        while (i < vector::length(&m.members)) {
            assert!(vector::borrow(&m.members, i).owner != who, STALE);
            i += 1;
        };
        vector::push_back(&mut m.members, Member { owner: who, capacity, active: true, busy: false });
    }
    public entry fun leave(a: &signer) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        let i = member(m, address_of(a));
        let v = vector::borrow_mut(&mut m.members, i);
        assert!(!v.busy && v.active, OPEN);
        v.active = false;
    }

    public entry fun open(a: &signer, agent: address, capital: u64, reserve: u64, ceiling: u64) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        let owner = address_of(a);
        separate(m, owner);
        separate(m, agent);
        assert!(owner != agent && reserve > 0 && capital > reserve && ceiling <= capital &&
            vector::length(&m.wallets) < 32, LIMIT);
        vector::push_back(&mut m.wallets, Wallet { owner, agent, revision: 1, reserve, ceiling,
            held: 0, spent: 0, cash: coin::withdraw<Libra2Coin>(a, capital), active: true });
    }
    public entry fun rotate(a: &signer, w: u64, revision: u64, agent: address) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        separate(m, agent);
        let b = vector::borrow_mut(&mut m.wallets, w);
        assert!(address_of(a) == b.owner && b.revision == revision && b.active &&
            agent != b.agent && agent != b.owner, AUTH);
        b.agent = agent;
        b.revision += 1;
    }
    public entry fun close(a: &signer, w: u64) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        let b = vector::borrow_mut(&mut m.wallets, w);
        assert!(b.active && b.owner == address_of(a) && b.held == 0, OPEN);
        b.active = false;
        coin::deposit(b.owner, coin::extract_all(&mut b.cash));
    }

    fun add(m: &mut Market, owner: address, source: vector<u8>, grade: u64, remaining: u64, rate: u64) {
        let i = 0;
        assert!(vector::length(&m.stock) < 64 && vector::length(&source) == 32 &&
            remaining > 0 && grade > 0 && rate >= 1000 && rate <= 200000, LIMIT);
        while (i < vector::length(&m.stock)) {
            assert!(vector::borrow(&m.stock, i).source != source, STALE);
            i += 1;
        };
        vector::push_back(&mut m.stock, Stock {owner, source, grade, remaining, revision: 1, rate,
            locked: false, retired: false});
    }
    public entry fun register(a: &signer, source: vector<u8>, grade: u64, length: u64, rate: u64) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        let owner = address_of(a);
        let i = member(m, owner);
        let v = vector::borrow_mut(&mut m.members, i);
        assert!(v.active && length <= v.capacity, LIMIT);
        v.capacity -= length;
        m.issued += length;
        add(m, owner, source, grade, length, rate);
    }
    fun free(s: &Stock, who: address, revision: u64) {
        assert!(s.owner == who && !s.locked && !s.retired && s.revision == revision, STALE);
    }
    public entry fun split(a: &signer, id: u64, rev: u64, length: u64, source: vector<u8>) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        let s = vector::borrow_mut(&mut m.stock, id);
        free(s, address_of(a), rev);
        assert!(length < s.remaining, LIMIT);
        s.remaining -= length;
        s.revision += 1;
        let grade = s.grade;
        let rate = s.rate;
        add(m, address_of(a), source, grade, length, rate);
    }
    public entry fun transfer(a: &signer, id: u64, rev: u64, owner: address) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        let i = member(m, owner);
        assert!(vector::borrow(&m.members, i).active, AUTH);
        let s = vector::borrow_mut(&mut m.stock, id);
        free(s, address_of(a), rev);
        s.owner = owner;
        s.revision += 1;
    }
    // Compatible feedstock only. The laboratory assumes lossless joining.
    public entry fun combine(a: &signer, id: u64, rev: u64, other: u64, other_rev: u64) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        assert!(id != other, STALE);
        let s = vector::borrow_mut(&mut m.stock, other);
        free(s, address_of(a), other_rev);
        let length = s.remaining;
        let grade = s.grade;
        s.remaining = 0;
        s.retired = true;
        s.revision += 1;
        let s = vector::borrow_mut(&mut m.stock, id);
        free(s, address_of(a), rev);
        assert!(s.grade == grade, QUALITY);
        s.remaining += length;
        s.revision += 1;
    }
    public entry fun retire(a: &signer, id: u64, rev: u64) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        let s = vector::borrow_mut(&mut m.stock, id);
        free(s, address_of(a), rev);
        m.waste += s.remaining;
        s.remaining = 0;
        s.retired = true;
        s.revision += 1;
    }

    public entry fun reserve(a: &signer, wallet: u64, mandate: u64, lot: u64, stock_revision: u64,
        seller: address, count: u64, rate: u64, deadline: u64, consumer: address, terms: vector<u8>) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        assert!(vector::length(&m.jobs) < 128 && vector::length(&terms) == 32, LIMIT);
        let i = 0;
        while (i < vector::length(&m.jobs)) {
            assert!(vector::borrow(&m.jobs, i).terms != terms, STALE);
            i += 1;
        };
        let ix = member(m, seller);
        let v = vector::borrow_mut(&mut m.members, ix);
        let s = vector::borrow_mut(&mut m.stock, lot);
        let b = vector::borrow_mut(&mut m.wallets, wallet);
        assert!(b.agent == address_of(a) && b.active && b.revision == mandate &&
            seller != b.agent && seller != b.owner, AUTH);
        free(s, seller, stock_revision);
        assert!(v.active && !v.busy && count > 0 && count <= 10 &&
            count * 21 <= s.remaining && rate == s.rate, LIMIT);
        assert!(deadline > now_seconds() && deadline <= now_seconds() + 300, TIME);
        let price = count * rate + REVIEW + ADMIN;
        assert!(price + b.spent + b.held <= b.ceiling &&
            price + b.reserve <= coin::value(&b.cash), LIMIT);
        b.held += price;
        s.locked = true;
        v.busy = true;
        let escrow = coin::extract(&mut b.cash, price);
        vector::push_back(&mut m.jobs, Job { lot, stock_revision, wallet, mandate, seller, consumer,
            terms, count, rate, deadline, escrow, stage: 1, units: 0, artifact: vector[],
            receipt: vector[], reviewer: @0x0, challenge_until: 0, consumed: false });
    }

    public entry fun begin(a: &signer, id: u64, terms: vector<u8>, units: u64) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        let j = vector::borrow_mut(&mut m.jobs, id);
        assert!(j.seller == address_of(a) && j.terms == terms && j.stage == 1, AUTH);
        assert!(now_seconds() < j.deadline && units > 0 && units <= j.count, TIME);
        let s = vector::borrow_mut(&mut m.stock, j.lot);
        s.remaining -= 21 * units;
        m.output += 20 * units;
        m.kerf += units;
        j.stage = 2;
        j.units = units;
    }
    public entry fun deliver(a: &signer, id: u64, terms: vector<u8>, artifact: vector<u8>) acquires Market {
        let j = vector::borrow_mut(&mut borrow_global_mut<Market>(@institution).jobs, id);
        assert!(j.seller == address_of(a) && j.stage == 2 && j.terms == terms &&
            vector::length(&artifact) == 32 && now_seconds() < j.deadline, AUTH);
        j.artifact = artifact;
        j.stage = 3;
    }
    fun correct(j: &Job): bool {
        let v = j.terms;
        vector::append(&mut v, bcs::to_bytes(&j.units));
        vector::append(&mut v, bcs::to_bytes(&(j.units * 20)));
        j.artifact == hash::sha3_256(v)
    }
    public entry fun review(a: &signer, id: u64, artifact: vector<u8>, receipt: vector<u8>, award: u64) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        let who = address_of(a);
        let j = vector::borrow_mut(&mut m.jobs, id);
        assert!(j.stage == 3 && j.artifact == artifact && vector::length(&receipt) == 32, STALE);
        assert!(who == m.primary || who == m.backup, AUTH);
        assert!(award == if (correct(j)) j.units * j.rate else 0, QUALITY);
        j.receipt = receipt;
        j.reviewer = who;
        j.challenge_until = now_seconds() + 2;
        j.stage = if (award > 0) 4 else 7;
    }
    public entry fun challenge(a: &signer, id: u64, conflicting: vector<u8>) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        let j = vector::borrow_mut(&mut m.jobs, id);
        assert!(j.stage == 4 && now_seconds() <= j.challenge_until && j.reviewer != address_of(a)
            && (address_of(a) == m.primary || address_of(a) == m.backup)
            && vector::length(&conflicting) == 32 && conflicting != j.artifact, AUTH);
        j.stage = 7;
    }
    public entry fun resolve(_a: &signer, id: u64) acquires Market {
        let j = vector::borrow_mut(&mut borrow_global_mut<Market>(@institution).jobs, id);
        assert!(j.stage == 7, STALE);
        j.stage = if (correct(j)) 4 else 9;
        j.challenge_until = 0;
    }
    public entry fun expire(_a: &signer, id: u64) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        let j = vector::borrow_mut(&mut m.jobs, id);
        assert!(now_seconds() >= j.deadline && (j.stage == 1 || j.stage == 2), TIME);
        if (j.stage == 2) {
            j.stage = 8;
        } else {
            let b = vector::borrow_mut(&mut m.wallets, j.wallet);
            b.held -= coin::value(&j.escrow);
            coin::merge(&mut b.cash, coin::extract_all(&mut j.escrow));
            let s = vector::borrow_mut(&mut m.stock, j.lot);
            s.locked = false;
            s.revision += 1;
            j.stage = 6;
            let who = j.seller;
            let i = member(m, who);
            vector::borrow_mut(&mut m.members, i).busy = false;
        };
    }
    public entry fun settle(_a: &signer, id: u64, terms: vector<u8>) acquires Market {
        let m = borrow_global_mut<Market>(@institution);
        let j = vector::borrow_mut(&mut m.jobs, id);
        assert!((j.stage == 4 || j.stage == 9) && now_seconds() > j.challenge_until && j.terms == terms, STALE);
        let b = vector::borrow_mut(&mut m.wallets, j.wallet);
        let total = coin::value(&j.escrow);
        b.held -= total;
        let payment = if (j.stage == 4) j.units * j.rate else 0;
        let admin = if (payment > 0) ADMIN else 0;
        coin::deposit(j.reviewer, coin::extract(&mut j.escrow, REVIEW));
        if (payment > 0) {
            coin::deposit(j.seller, coin::extract(&mut j.escrow, payment));
            coin::deposit(m.enterprise, coin::extract(&mut j.escrow, admin));
        };
        b.spent += payment + admin + REVIEW;
        coin::merge(&mut b.cash, coin::extract_all(&mut j.escrow));
        let s = vector::borrow_mut(&mut m.stock, j.lot);
        s.locked = false;
        s.revision += 1;
        j.stage = if (payment > 0) 5 else 6;
        let who = j.seller;
        let i = member(m, who);
        vector::borrow_mut(&mut m.members, i).busy = false;
    }
    public entry fun consume(a: &signer, id: u64, artifact: vector<u8>) acquires Market {
        let j = vector::borrow_mut(&mut borrow_global_mut<Market>(@institution).jobs, id);
        assert!(j.stage == 5 && j.consumer != @0x0 && j.consumer == address_of(a) &&
            j.artifact == artifact && !j.consumed, AUTH);
        j.consumed = true;
    }
}
