// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
/// Genesis XXV. The XXIV exit charter plus a lawful return. A retired principal resumes as
/// itself: lifetime gross, lots, worker slots, generation and obligations are never refilled,
/// and no grant that predates the return survives it. Chain 4, private test octas.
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
    // This private market has one mandatory controlling mandate. No principal
    // selects a group or opts out. Even a retired root remains in the sum.
    const SPONSOR_LIMIT: u64 = 3000000;
    const GROUP_CAP: u64 = 7;
    const FEE: u64 = 40000;
    const ORDERED: u64 = 1;
    const DELIVERED: u64 = 2;
    const HELD: u64 = 3;
    const PAID: u64 = 4;
    const REFUNDED: u64 = 5;

    struct Principal has store, drop, copy {
        id: address, controller: address, successor: address, approved: bool, joined: bool,
        recovering: bool, retired: bool, generation: u64, credit: u64, gross: u64, open: u64,
        role: u64, ask: u64, assembly: u64, expiry: u64, confirmed: bool
    }
    struct Delegate has store, drop, copy {
        agent: address, root: address, supplier: address, generation: u64,
        limit: u64, used: u64, until: u64, revoked: bool, accepted: bool
    }
    struct Job has store, drop, copy {
        id: vector<u8>, root: address, worker: address, supplier: address,
        generation: u64, price: u64, a: u64, b: u64,
        expires: u64, review: u64, result: u64, state: u64,
        parent: vector<u8>, stage: u64, lot: u64, owner: address, right: u64
    }
    // Immutable service terms. Payment is a separate pull claim so that
    // an unavailable payout destination cannot strand commercial settlement.
    struct Bid has store, copy, drop {
        keeper: address, price: u64, until: u64, earned: u64, drawn: u64
    }
    struct Cover has store, copy, drop {
        preferred: address, ceiling: u64, winner: address, closed: u64
    }
    struct Market has key {
        pin: vector<u8>, registrar: address, steward: address,
        people: vector<Principal>, grants: vector<Delegate>, jobs: vector<Job>,
        vault: Coin<Libra2Coin>, reserve: Coin<Libra2Coin>, bonds: Coin<Libra2Coin>,
        protected: Coin<Libra2Coin>, escrow: u64, fees: u64,
        bids: vector<Bid>, covers: vector<Cover>, contingent: u64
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
            let grant = vector::borrow(&m.grants, i);
            if (grant.agent == agent && grant.accepted) return i;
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
        assert!(find(m, k) == vector::length(&m.bids), AUTH);
        assert!(k != @0 && k != @institution && k != m.registrar && k != m.steward, AUTH);
        let i = 0;
        while (i < vector::length(&m.people)) {
            let x = vector::borrow(&m.people, i);
            assert!(x.id != k && (!x.confirmed || x.successor != k), AUTH);
            i = i + 1
        };
        i = 0;
        while (i < vector::length(&m.grants)) {
            let g = vector::borrow(&m.grants, i);
            assert!(!g.accepted || g.agent != k, AUTH);
            i = i + 1
        }
    }

    /// One firm quote per address. No exclusive right to close.
    public entry fun bid(s: &signer, p: vector<u8>, price: u64, until: u64) acquires Market {
        let m = checked(p);
        let keeper = address_of(s);
        available(m, keeper);
        assert!(vector::length(&m.bids) < 8 && price > 0 && price <= 200000, CAP);
        assert!(now_seconds() < until && until <= now_seconds() + 3600, TIME);
        vector::push_back(&mut m.bids, Bid { keeper, price, until, earned: 0, drawn: 0 })
    }

    fun find(m: &Market, k: address): u64 {
        let i = 0;
        while (i < vector::length(&m.bids)) {
            if (vector::borrow(&m.bids, i).keeper == k) break;
            i = i + 1
        };
        i
    }

    public entry fun collect(s: &signer, p: vector<u8>) acquires Market {
        let m = checked(p);
        let i = find(m, address_of(s));
        assert!(i < vector::length(&m.bids), AUTH);
        let b = vector::borrow_mut(&mut m.bids, i);
        let amount = b.earned - b.drawn;
        assert!(amount > 0, MONEY);
        b.drawn = b.earned;
        coin::deposit(b.keeper, coin::extract(&mut m.vault, amount))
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
            protected: coin::withdraw(s, 240000), escrow: 0, fees: 0, bids: vector[], covers: vector[], contingent: 0
        })
    }

    /// Admission requires two offices and a subsequent opt-in by the principal.
    public entry fun permit(s: &signer, p: vector<u8>, root: vector<u8>) acquires Market {
        let m = checked(p);
        let id = from_bcs::to_address(root);
        if (address_of(s) == m.registrar) {
            let k = 0;
            while (k < vector::length(&m.people)) {
                let x = vector::borrow_mut(&mut m.people, k);
                if (x.id == id) {
                    // XXV. The registrar reopens the door for a retired principal. It stays
                    // retired until both offices and the principal have acted, and nothing
                    // it may still do while retired depends on `joined`.
                    assert!(x.retired && x.joined && !x.recovering, AUTH);
                    x.joined = false;
                    x.approved = false;
                    return
                };
                k = k + 1
            };
            available(m, id);
            assert!(vector::length(&m.people) < 12, CAP);
            vector::push_back(&mut m.people, Principal {
                id, controller: id, successor: @0, approved: false, joined: false,
                recovering: false, retired: false, generation: 1, credit: 0, gross: 0, open: 0,
                role: 0, ask: 0, assembly: 0, expiry: 0, confirmed: false
            })
        } else {
            assert!(address_of(s) == m.steward, AUTH);
            let i = person(m, id);
            let x = vector::borrow_mut(&mut m.people, i);
            assert!(!x.approved, STATE);
            x.approved = true
        }
    }

    public entry fun join(s: &signer, p: vector<u8>, recovery: vector<u8>, deposit: u64,
                          role: u64, ask: u64, assembly: u64) acquires Market {
        let m = checked(p);
        let i = person(m, address_of(s));
        let successor = from_bcs::to_address(recovery);
        available(m, successor);
        let x = vector::borrow_mut(&mut m.people, i);
        // XXV. A retired principal has one way back, and it is not a second first admission:
        // `join` would overwrite its credit, role and nominated successor.
        assert!(x.approved && !x.joined && !x.retired, AUTH);
        // 1 customer, 2 prime, 3 finisher. Suppliers can only spend realized proceeds.
        assert!(deposit <= 12000000 && (role == 1 || deposit == 0), MONEY);
        assert!(role >= 1 && role <= 3, DATA);
        assert!(if (role == 1) ask == 0 else ask >= 120000 && ask <= 450000, DATA);
        assert!(if (role == 2) assembly >= 120000 && assembly <= 450000 else assembly == 0, DATA);
        x.role = role;
        x.ask = ask;
        x.assembly = assembly;
        x.expiry = now_seconds() + 3600;
        if (deposit > 0) coin::merge(&mut m.vault, coin::withdraw(s, deposit));
        x.credit = deposit;
        x.successor = successor;
        x.joined = true
    }

    /// XXV. A readmitted principal resumes under its original consumption. Only credit,
    /// the firm quote and the offer expiry are new. Every grant that names the returning
    /// party as customer or as supplier dies here, so evidence that treated such a grant
    /// as dead while the party was retired stays true for everybody who relied on it.
    public entry fun rejoin(s: &signer, p: vector<u8>, root: vector<u8>, deposit: u64,
                            ask: u64, assembly: u64) acquires Market {
        let m = checked(p);
        let id = from_bcs::to_address(root);
        let i = person(m, id);
        let x = vector::borrow_mut(&mut m.people, i);
        assert!(x.controller == address_of(s) && !x.recovering, AUTH);
        assert!(x.retired && !x.joined && x.approved, STATE);
        assert!(deposit <= 12000000 && (x.role == 1 || deposit == 0), MONEY);
        assert!(if (x.role == 1) ask == 0 else ask >= 120000 && ask <= 450000, DATA);
        assert!(if (x.role == 2) assembly >= 120000 && assembly <= 450000 else assembly == 0, DATA);
        x.ask = ask;
        x.assembly = assembly;
        x.expiry = now_seconds() + 3600;
        x.credit = x.credit + deposit;
        x.joined = true;
        x.retired = false;
        if (deposit > 0) coin::merge(&mut m.vault, coin::withdraw(s, deposit));
        // BEGIN no-resurrection
        let k = vector::length(&m.grants);
        while (k > 0) {
            k = k - 1;
            let g = vector::borrow_mut(&mut m.grants, k);
            if (g.root == id || g.supplier == id) {
                // An accepted slot stays consumed. An open proposal is withdrawn.
                if (g.accepted) g.revoked = true
                else { vector::swap_remove(&mut m.grants, k); }
            }
        };
        // END no-resurrection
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
        assert!(live(&x), AUTH);
        assert!(supplier != id && live(vector::borrow(&m.people, person(m, supplier))), AUTH);
        // Six non-renewable slots per principal, including retired generations.
        // Replication cannot fill the other eleven principals' grant space.
        let i = 0;
        let count = 0;
        while (i < vector::length(&m.grants)) {
            let proposed = vector::borrow(&m.grants, i);
            if (proposed.root == id) {
                if (address_of(s) == agent && proposed.agent == agent &&
                    proposed.supplier == supplier && proposed.generation == x.generation &&
                    proposed.limit == limit && proposed.until == until && !proposed.accepted) {
                    assert!(now_seconds() < until, TIME);
                    vector::borrow_mut(&mut m.grants, i).accepted = true;
                    return
                };
                if (proposed.accepted || now_seconds() < proposed.until) count = count + 1
            };
            i = i + 1
        };
        assert!(x.controller == address_of(s), AUTH);
        assert!(count < 6 && limit > 0 && limit <= LIMIT, CAP);
        assert!(until > now_seconds() && until <= now_seconds() + 3600, TIME);
        // Only unconfirmed expired offers can be recycled.
        let k = vector::length(&m.grants);
        while (k > 0) {
            k = k - 1;
            let old = vector::borrow(&m.grants, k);
            if (!old.accepted && old.until <= now_seconds()) {
                vector::swap_remove(&mut m.grants, k);
            }
        };
        vector::push_back(&mut m.grants, Delegate {
            agent, root: id, supplier, generation: x.generation, limit, used: 0, until, revoked: false, accepted: false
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
        let prior = *vector::borrow(&m.people, i);
        assert!((prior.joined || prior.retired) && prior.generation == 1, STATE);
        // First call consents to the nomination. A separate call initiates recovery.
        if (!prior.confirmed) {
            assert!(address_of(s) == prior.successor && now_seconds() < prior.expiry, AUTH);
            available(m, prior.successor);
            vector::borrow_mut(&mut m.people, i).confirmed = true;
            return
        };
        let x = vector::borrow_mut(&mut m.people, i);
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
        assert!((x.joined || x.retired) && !x.recovering && address_of(s) == x.controller, AUTH);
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
        let total = price;
        let k = 0;
        while (k < vector::length(&m.people)) {
            total = total + vector::borrow(&m.people, k).gross;
            k = k + 1
        };
        assert!(total <= SPONSOR_LIMIT, GROUP_CAP);
        assert!(price <= x.credit, MONEY);
        (i, j)
    }

    public entry fun order(s: &signer, p: vector<u8>, id: vector<u8>, seller: vector<u8>,
                           price: u64, a: u64, b: u64, parent: vector<u8>, lot: u64) acquires Market {
        book(s, p, id, seller, price, a, b, parent, lot, @0, 0)
    }

    /// Covered first transformation. The last two arguments identify the
    /// preferred bidder (zero for fixed bounty) and 6 * call ceiling + lot.
    public entry fun backed(s: &signer, p: vector<u8>, id: vector<u8>, seller: vector<u8>,
                           price: u64, a: u64, b: u64, preferred: vector<u8>, terms: u64) acquires Market {
        let ceiling = terms / 6;
        assert!(ceiling > 0 && ceiling <= 200000, CAP);
        book(s, p, id, seller, price, a, b, std::bcs::to_bytes(&@0),
            terms % 6, from_bcs::to_address(preferred), ceiling)
    }

    fun book(s: &signer, p: vector<u8>, id: vector<u8>, seller: vector<u8>,
             price: u64, a: u64, b: u64, parent: vector<u8>, lot: u64,
             preferred: address, ceiling: u64) acquires Market {
        let m = checked(p);
        assert!(vector::length(&id) == 32 && a >= 10 && a <= 89 && b >= 10 && b <= 89, DATA);
        assert!(vector::length(&parent) == 32 && id != std::bcs::to_bytes(&@0)
            && lot < 6 && a + b <= 92, DATA);
        assert!(price >= 120000 && price <= 450000, DATA);
        let supplier = from_bcs::to_address(seller);
        let worker = address_of(s);
        if (preferred != @0) {
            let index = find(m, preferred);
            assert!(index < vector::length(&m.bids), AUTH);
            let bid = vector::borrow(&m.bids, index);
            assert!(bid.price == ceiling, DATA);
            assert!(now_seconds() < bid.until, TIME)
        };
        let exposure = price + ceiling;
        let (i, j) = authorize(m, worker, supplier, exposure);
        let provider = *vector::borrow(&m.people, person(m, supplier));
        assert!(live(&provider) && now_seconds() < provider.expiry, AUTH);
        let buyer = *vector::borrow(&m.people, j);
        let stage = 1;
        let owner = buyer.id;
        if (parent == std::bcs::to_bytes(&@0)) {
            assert!(buyer.role == 1 && provider.role == 2, AUTH)
        } else {
            let source = vector::borrow(&m.jobs, job(m, &parent));
            assert!(source.state == PAID && source.stage < 3 && source.lot == lot &&
                source.a == a && source.b == b, STATE);
            stage = source.stage + 1;
            owner = source.owner;
            if (stage == 2) {
                assert!(source.supplier == buyer.id && buyer.role == 2 && provider.role == 3, AUTH)
            } else {
                assert!(owner == buyer.id && buyer.role == 1 && supplier == source.root, AUTH)
            }
        };
        assert!(price == (if (stage == 3) provider.assembly else provider.ask), DATA);
        let k = 0;
        let busy = 0;
        while (k < vector::length(&m.jobs)) {
            let r = vector::borrow(&m.jobs, k);
            assert!(r.id != id, STATE);
            // An undelivered timeout releases a reversible booking. A bad
            // transformation consumes its input even if the buyer is refunded.
            if (r.state != REFUNDED || r.review != 0) {
                if (stage == 1) {
                    assert!(r.stage != 1 || r.owner != owner || r.lot != lot, STATE)
                } else assert!(r.parent != parent, STATE)
            };
            if (r.supplier == supplier && r.state < PAID) busy = busy + 1;
            // XXIV. One open first cut per delegated worker. A finite authorization range
            // therefore bounds both the money and the number of hidden first-cut orders.
            if (stage == 1 && r.worker == worker && r.stage == 1 && r.state < PAID) abort CAP;
            k = k + 1
        };
        assert!(k < 96 && busy < 3, CAP);
        assert!(coin::value(&m.reserve) >= 3200000 + price / 8, MONEY);
        let g = vector::borrow_mut(&mut m.grants, i);
        vector::push_back(&mut m.covers, Cover { preferred, ceiling, winner: @0, closed: 0 });
        m.contingent = m.contingent + ceiling;
        g.used = g.used + exposure;
        let x = vector::borrow_mut(&mut m.people, j);
        x.credit = x.credit - exposure;
        x.gross = x.gross + exposure;
        x.open = x.open + 1;
        m.escrow = m.escrow + price;
        coin::merge(&mut m.bonds, coin::extract(&mut m.reserve, price / 8));
        vector::push_back(&mut m.jobs, Job { id, root: x.id, worker, supplier,
            generation: x.generation, price, a, b, expires: now_seconds() + 40,
            review: 0, result: 0, state: ORDERED,
            parent, stage, lot, owner, right: 0 })
    }

    /// Deposit a claim, not a verdict. Even a faulty claim remains available for review.
    public entry fun deliver(s: &signer, p: vector<u8>, id: vector<u8>, result: u64, right: u64) acquires Market {
        let m = checked(p);
        let i = job(m, &id);
        let seller = vector::borrow(&m.jobs, i).supplier;
        let x = vector::borrow(&m.people, person(m, seller));
        assert!(!x.recovering && x.controller == address_of(s), AUTH);
        let r = vector::borrow_mut(&mut m.jobs, i);
        assert!(r.state == ORDERED && result <= 100 && right <= 100, STATE);
        assert!(now_seconds() <= r.expires, TIME);
        r.result = result;
        r.right = right;
        r.review = now_seconds() + 18;
        r.state = DELIVERED
    }

    // The signed witness is two blank lengths, two finished lengths, or
    // the mating joint coordinate and the end coordinate of the assembled rail.
    fun correct(r: &Job): bool {
        if (r.stage == 1) r.result == r.a + 2 && r.right == r.b + 4
        else if (r.stage == 2) r.result == r.a && r.right == r.b
        else r.result == r.a && r.right == r.a + r.b
    }

    fun finish(m: &mut Market, i: u64, pay: bool, caller: address) {
        let r = *vector::borrow(&m.jobs, i);
        assert!(r.state < PAID && (!pay || correct(&r)), STATE);
        let c = *vector::borrow(&m.covers, i);
        let k = find(m, caller);
        let due = if (r.state == ORDERED) r.expires + 1 else r.review;
        // A quoted service earns up to 12 seconds of priority, then any
        // registered backup can earn the same fee. Public closure never waits.
        let award = c.ceiling > 0 && k < vector::length(&m.bids) &&
            (c.preferred == @0 || caller == c.preferred || now_seconds() >= due + 12);
        vector::borrow_mut(&mut m.covers, i).closed = now_seconds();
        m.contingent = m.contingent - c.ceiling;
        if (award) {
            let b = vector::borrow_mut(&mut m.bids, k);
            b.earned = b.earned + c.ceiling;
            vector::borrow_mut(&mut m.covers, i).winner = caller
        };
        let buyer = person(m, r.root);
        let x = vector::borrow_mut(&mut m.people, buyer);
        if (!award) x.credit = x.credit + c.ceiling;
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
        finish(m, i, true, @0)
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
        finish(m, i, pay, address_of(_s))
    }

    public entry fun refund(_s: &signer, p: vector<u8>, id: vector<u8>) acquires Market {
        let m = checked(p);
        let i = job(m, &id);
        let r = vector::borrow(&m.jobs, i);
        assert!(r.state == ORDERED && now_seconds() > r.expires, TIME);
        finish(m, i, false, address_of(_s))
    }
}
