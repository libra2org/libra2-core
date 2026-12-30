// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
/// Genesis XX. An immutable commercial charter for private chain 4.
module institution::lot {
    use std::signer::address_of;
    use std::vector;
    use libra2_std::from_bcs;
    use libra2_framework::chain_id;
    use libra2_framework::coin::{Self, Coin};
    use libra2_framework::libra2_coin::Libra2Coin;
    use libra2_framework::timestamp::now_seconds;

    const AUTH: u64 = 1;
    const DATA: u64 = 2;
    const CAP: u64 = 3;
    const STATE: u64 = 4;
    const TIME: u64 = 5;
    const MONEY: u64 = 6;
    const LIMIT: u64 = 1000000;
    const FEE: u64 = 40000;
    const ORDERED: u64 = 1;
    const DELIVERED: u64 = 2;
    const HELD: u64 = 3;
    const PAID: u64 = 4;
    const REFUNDED: u64 = 5;

    struct Principal has store, drop, copy {
        id: address, controller: address, successor: address, approved: bool, joined: bool,
        recovering: bool, retired: bool, generation: u64, credit: u64, gross: u64, open: u64
    }
    struct Delegate has store, drop, copy {
        agent: address, root: address, supplier: address, generation: u64,
        limit: u64, used: u64, until: u64, revoked: bool
    }
    struct Job has store, drop, copy {
        id: vector<u8>, root: address, worker: address, supplier: address,
        generation: u64, price: u64, a: u64, b: u64,
        expires: u64, review: u64, result: u64, state: u64
    }
    struct Market has key {
        pin: vector<u8>, registrar: address, steward: address,
        people: vector<Principal>, grants: vector<Delegate>, jobs: vector<Job>,
        vault: Coin<Libra2Coin>, reserve: Coin<Libra2Coin>, bonds: Coin<Libra2Coin>,
        protected: Coin<Libra2Coin>, escrow: u64, fees: u64
    }

    inline fun checked(p: vector<u8>): &mut Market {
        let m = borrow_global_mut<Market>(@institution);
        assert!(p == m.pin, AUTH);
        m
    }

    fun person(m: &Market, id: address): u64 {
        let i = 0;
        while (i < vector::length(&m.people)) {
            if (vector::borrow(&m.people, i).id == id) return i;
            i = i + 1
        };
        abort AUTH
    }

    fun delegate(m: &Market, agent: address): u64 {
        let i = 0;
        while (i < vector::length(&m.grants)) {
            if (vector::borrow(&m.grants, i).agent == agent) return i;
            i = i + 1
        };
        abort AUTH
    }

    fun job(m: &Market, id: &vector<u8>): u64 {
        let i = 0;
        while (i < vector::length(&m.jobs)) {
            if (&vector::borrow(&m.jobs, i).id == id) return i;
            i = i + 1
        };
        abort STATE
    }

    fun available(m: &Market, k: address) {
        assert!(k != @0 && k != @institution && k != m.registrar && k != m.steward, AUTH);
        let i = 0;
        while (i < vector::length(&m.people)) {
            let x = vector::borrow(&m.people, i);
            assert!(x.id != k && x.successor != k, AUTH);
            i = i + 1
        };
        i = 0;
        while (i < vector::length(&m.grants)) {
            assert!(vector::borrow(&m.grants, i).agent != k, AUTH);
            i = i + 1
        }
    }

    fun live(x: &Principal): bool { x.joined && !x.retired && !x.recovering }

    public entry fun form(s: &signer, pin: vector<u8>, reg: vector<u8>, admin: vector<u8>) {
        assert!(chain_id::get() == 4 && address_of(s) == @institution, AUTH);
        assert!(vector::length(&pin) == 32, DATA);
        let registrar = from_bcs::to_address(reg);
        let steward = from_bcs::to_address(admin);
        assert!(registrar != @0 && steward != @0 && registrar != steward &&
            registrar != @institution && steward != @institution, AUTH);
        move_to(s, Market {
            pin, registrar, steward, people: vector[], grants: vector[], jobs: vector[],
            vault: coin::zero(), reserve: coin::withdraw(s, 4000000), bonds: coin::zero(),
            protected: coin::withdraw(s, 240000), escrow: 0, fees: 0
        })
    }

    /// Admission requires two offices and a subsequent opt-in by the principal.
    public entry fun permit(s: &signer, p: vector<u8>, root: vector<u8>) acquires Market {
        let m = checked(p);
        let id = from_bcs::to_address(root);
        if (address_of(s) == m.registrar) {
            available(m, id);
            assert!(vector::length(&m.people) < 12, CAP);
            vector::push_back(&mut m.people, Principal {
                id, controller: id, successor: @0, approved: false, joined: false,
                recovering: false, retired: false, generation: 1, credit: 0, gross: 0, open: 0
            })
        } else {
            assert!(address_of(s) == m.steward, AUTH);
            let i = person(m, id);
            let x = vector::borrow_mut(&mut m.people, i);
            assert!(!x.approved, STATE);
            x.approved = true
        }
    }

    public entry fun join(s: &signer, p: vector<u8>, recovery: vector<u8>, deposit: u64) acquires Market {
        let m = checked(p);
        let i = person(m, address_of(s));
        let successor = from_bcs::to_address(recovery);
        available(m, successor);
        let x = vector::borrow_mut(&mut m.people, i);
        assert!(x.approved && !x.joined, AUTH);
        assert!(deposit <= 12000000, MONEY);
        if (deposit > 0) coin::merge(&mut m.vault, coin::withdraw(s, deposit));
        x.credit = deposit;
        x.successor = successor;
        x.joined = true
    }

    /// A grant can attenuate but never increase a principal's spending ceiling.
    public entry fun grant(s: &signer, p: vector<u8>, root: vector<u8>, worker: vector<u8>,
                           seller: vector<u8>, limit: u64, until: u64) acquires Market {
        let m = checked(p);
        let id = from_bcs::to_address(root);
        let agent = from_bcs::to_address(worker);
        let supplier = from_bcs::to_address(seller);
        available(m, agent);
        let x = *vector::borrow(&m.people, person(m, id));
        assert!(x.controller == address_of(s) && live(&x), AUTH);
        assert!(supplier != id && live(vector::borrow(&m.people, person(m, supplier))), AUTH);
        // Six non-renewable slots per principal, including retired generations.
        // Replication cannot fill the other eleven principals' grant space.
        let i = 0;
        let count = 0;
        while (i < vector::length(&m.grants)) {
            if (vector::borrow(&m.grants, i).root == id) count = count + 1;
            i = i + 1
        };
        assert!(count < 6 && limit > 0 && limit <= LIMIT, CAP);
        assert!(until > now_seconds() && until <= now_seconds() + 3600, TIME);
        vector::push_back(&mut m.grants, Delegate {
            agent, root: id, supplier, generation: x.generation, limit, used: 0, until, revoked: false
        })
    }

    public entry fun suspend(s: &signer, p: vector<u8>, worker: vector<u8>) acquires Market {
        let m = checked(p);
        let i = delegate(m, from_bcs::to_address(worker));
        let g = *vector::borrow(&m.grants, i);
        let x = vector::borrow(&m.people, person(m, g.root));
        assert!(address_of(s) == x.controller && !x.recovering && !g.revoked, AUTH);
        vector::borrow_mut(&mut m.grants, i).revoked = true
    }

    /// One precommitted successor can freeze new mandates. Only the steward can ratify.
    /// A retired principal stays retired, including when recovery is needed to withdraw.
    public entry fun rotate(s: &signer, p: vector<u8>, root: vector<u8>) acquires Market {
        let m = checked(p);
        let i = person(m, from_bcs::to_address(root));
        let x = vector::borrow_mut(&mut m.people, i);
        assert!(x.joined && x.generation == 1, STATE);
        if (!x.recovering) {
            assert!(address_of(s) == x.successor, AUTH);
            x.recovering = true
        } else {
            assert!(address_of(s) == m.steward, AUTH);
            x.generation = 2;
            x.controller = x.successor;
            x.recovering = false
        }
    }

    public entry fun leave(s: &signer, p: vector<u8>, root: vector<u8>) acquires Market {
        let m = checked(p);
        let i = person(m, from_bcs::to_address(root));
        let x = vector::borrow_mut(&mut m.people, i);
        assert!(live(x) && address_of(s) == x.controller, AUTH);
        x.retired = true
    }

    public entry fun withdraw(s: &signer, p: vector<u8>, root: vector<u8>, amount: u64) acquires Market {
        let m = checked(p);
        let i = person(m, from_bcs::to_address(root));
        let x = vector::borrow_mut(&mut m.people, i);
        assert!(x.joined && !x.recovering && address_of(s) == x.controller, AUTH);
        assert!(amount > 0 && amount <= x.credit, MONEY);
        x.credit = x.credit - amount;
        coin::deposit(x.controller, coin::extract(&mut m.vault, amount))
    }

    fun authorize(m: &Market, worker: address, supplier: address, price: u64): (u64, u64) {
        let i = delegate(m, worker);
        let g = vector::borrow(&m.grants, i);
        let j = person(m, g.root);
        let x = vector::borrow(&m.people, j);
        assert!(live(x) && !g.revoked && g.generation == x.generation && g.supplier == supplier, AUTH);
        assert!(now_seconds() < g.until, TIME);
        assert!(g.used + price <= g.limit && x.gross + price <= LIMIT && x.open < 2, CAP);
        assert!(price <= x.credit, MONEY);
        (i, j)
    }

    public entry fun order(s: &signer, p: vector<u8>, id: vector<u8>, seller: vector<u8>,
                           price: u64, a: u64, b: u64) acquires Market {
        let m = checked(p);
        assert!(vector::length(&id) == 32 && a >= 10 && a <= 89 && b >= 10 && b <= 89, DATA);
        assert!(price >= 120000 && price <= 450000, DATA);
        let supplier = from_bcs::to_address(seller);
        let worker = address_of(s);
        let (i, j) = authorize(m, worker, supplier, price);
        assert!(live(vector::borrow(&m.people, person(m, supplier))), AUTH);
        let k = 0;
        let busy = 0;
        while (k < vector::length(&m.jobs)) {
            let r = vector::borrow(&m.jobs, k);
            assert!(r.id != id, STATE);
            if (r.supplier == supplier && r.state < PAID) busy = busy + 1;
            k = k + 1
        };
        assert!(k < 96 && busy < 3, CAP);
        assert!(coin::value(&m.reserve) >= 3200000 + price / 8, MONEY);
        let g = vector::borrow_mut(&mut m.grants, i);
        g.used = g.used + price;
        let x = vector::borrow_mut(&mut m.people, j);
        x.credit = x.credit - price;
        x.gross = x.gross + price;
        x.open = x.open + 1;
        m.escrow = m.escrow + price;
        coin::merge(&mut m.bonds, coin::extract(&mut m.reserve, price / 8));
        vector::push_back(&mut m.jobs, Job { id, root: x.id, worker, supplier,
            generation: x.generation, price, a, b, expires: now_seconds() + 90,
            review: 0, result: 0, state: ORDERED })
    }

    /// Deposit a claim, not a verdict. Even a faulty claim remains available for review.
    public entry fun deliver(s: &signer, p: vector<u8>, id: vector<u8>, result: u64) acquires Market {
        let m = checked(p);
        let i = job(m, &id);
        let seller = vector::borrow(&m.jobs, i).supplier;
        let x = vector::borrow(&m.people, person(m, seller));
        assert!(!x.recovering && x.controller == address_of(s), AUTH);
        let r = vector::borrow_mut(&mut m.jobs, i);
        assert!(r.state == ORDERED && (result == 1 || result == 2), STATE);
        assert!(now_seconds() <= r.expires, TIME);
        r.result = result;
        r.review = now_seconds() + 30;
        r.state = DELIVERED
    }

    fun correct(r: &Job): bool { r.result == (if (r.a + r.b + 2 <= 100) 1 else 2) }

    fun finish(m: &mut Market, i: u64, pay: bool) {
        let r = *vector::borrow(&m.jobs, i);
        assert!(r.state < PAID && (!pay || correct(&r)), STATE);
        let buyer = person(m, r.root);
        let x = vector::borrow_mut(&mut m.people, buyer);
        x.open = x.open - 1;
        let recipient = if (pay) person(m, r.supplier) else buyer;
        let y = vector::borrow_mut(&mut m.people, recipient);
        y.credit = y.credit + r.price - (if (pay) FEE else 0);
        m.escrow = m.escrow - r.price;
        coin::merge(&mut m.reserve, coin::extract(&mut m.bonds, r.price / 8));
        vector::borrow_mut(&mut m.jobs, i).state = if (pay) PAID else REFUNDED;
        if (pay) {
            coin::deposit(m.registrar, coin::extract(&mut m.vault, 30000));
            coin::deposit(m.steward, coin::extract(&mut m.vault, 10000));
            m.fees = m.fees + FEE
        }
    }

    fun controller(m: &Market, s: &signer, i: u64) {
        let x = vector::borrow(&m.people, person(m, vector::borrow(&m.jobs, i).root));
        assert!(address_of(s) == x.controller && !x.recovering, AUTH)
    }

    public entry fun consume(s: &signer, p: vector<u8>, id: vector<u8>) acquires Market {
        let m = checked(p);
        let i = job(m, &id);
        controller(m, s, i);
        assert!(vector::borrow(&m.jobs, i).state == DELIVERED, STATE);
        finish(m, i, true)
    }

    public entry fun hold(s: &signer, p: vector<u8>, id: vector<u8>) acquires Market {
        let m = checked(p);
        let i = job(m, &id);
        controller(m, s, i);
        let r = vector::borrow_mut(&mut m.jobs, i);
        assert!(r.state == DELIVERED, STATE);
        r.state = HELD
    }

    /// Anyone can advance an objective claim, nobody can choose its beneficiary.
    public entry fun resolve(_s: &signer, p: vector<u8>, id: vector<u8>) acquires Market {
        let m = checked(p);
        let i = job(m, &id);
        let r = vector::borrow(&m.jobs, i);
        assert!(r.state == HELD || (r.state == DELIVERED && now_seconds() >= r.review), STATE);
        let pay = correct(r);
        finish(m, i, pay)
    }

    public entry fun refund(_s: &signer, p: vector<u8>, id: vector<u8>) acquires Market {
        let m = checked(p);
        let i = job(m, &id);
        let r = vector::borrow(&m.jobs, i);
        assert!(r.state == ORDERED && now_seconds() > r.expires, TIME);
        finish(m, i, false)
    }
}
