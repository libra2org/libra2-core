/// Disposable post-genesis profile. The principal is the storage address,
/// never a capability to withdraw funds. All amounts are integer LBT octas.
module institution::agent_org {
    use std::signer::address_of;
    use std::vector;
    use libra2_framework::coin::{Self, Coin};
    use libra2_framework::libra2_coin::Libra2Coin;
    use libra2_framework::timestamp::now_seconds;
    use libra2_framework::transaction_context;
    use libra2_framework::chain_id;

    const E_AUTH: u64 = 1;
    const E_STALE: u64 = 2;
    const E_TERMS: u64 = 3;
    const E_BUSY: u64 = 4;
    const E_LIMIT: u64 = 5;
    const E_PENDING: u64 = 6;
    const E_UNKNOWN: u64 = 7;
    const E_ROLE: u64 = 8;

    // Positions: planner, controller, guardian, verifier, contributor,
    // procurement A, procurement B. Each active member has one role.
    struct Member has store, drop, copy {
        who: address, role: u64, since: u64, until: u64, retired: bool
    }
    struct Authority has store, drop {
        agent: address, generation: u64, beneficiary: address, operation: u64,
        single: u64, ceiling: u64, used: u64, until: u64, revoked: bool
    }
    struct Job has store, drop {
        id: vector<u8>, generation: u64, kind: u64, actor: address, party: address,
        price: u64, deadline: u64, result: vector<u8>, state: u64
    }
    struct Motion has store, drop {
        number: u64, kind: u64, value: u64, candidate: address,
        commitment: vector<u8>, until: u64, ready: u64, generation: u64
    }
    struct Institution has key {
        charter: vector<u8>, generation: u64, status: u64, expiry: u64,
        members: vector<Member>, history: vector<Member>, motions: vector<Motion>,
        next: u64, capital: Coin<Libra2Coin>, earnings: Coin<Libra2Coin>,
        contributed: u64, protected: u64, revenue: u64, distributed: u64,
        budget: u64, spent: u64, held: u64, threshold: u64,
        mandates: vector<Authority>, jobs: vector<Job>, open: u64
    }

    fun eligible(o: &Institution, role: u64, who: address): bool {
        let m = vector::borrow(&o.members, role);
        !m.retired && m.who == who && now_seconds() < m.until
    }
    fun active(o: &Institution, g: u64) {
        assert!(o.status == 0 && g == o.generation && now_seconds() < o.expiry, E_STALE);
    }
    fun external(o: &Institution, who: address) {
        assert!(who != @0x0 && who != @institution, E_ROLE);
        vector::for_each_ref(&o.members, |m|assert!(m.who != who, E_ROLE));
        vector::for_each_ref(&o.history, |m|assert!(m.who != who, E_ROLE));
    }
    public entry fun create(a: &signer, charter: vector<u8>, roster: vector < address>,
        expiry: u64, capital: u64, protected: u64, budget: u64, threshold: u64) {
        assert!(chain_id::get() == 4 && vector::length(&charter)==32, E_TERMS);
        assert!(vector::length(&roster)==7 && *vector::borrow(&roster,0)==address_of(a), E_ROLE);
        assert!(expiry>now_seconds() && capital>=protected && protected>0 && threshold <= budget, E_LIMIT);
        let members = vector[];
        let i = 0;
        while (i < 7) {
            let who = *vector::borrow(&roster,i);
            let j = 0;
            while (j < i) {
                assert!(who != *vector::borrow(&roster,j), E_ROLE);
                j = j+1;
            };
            assert!(who != @0x0 && who != @institution, E_ROLE);
            vector::push_back(&mut members, Member {who,role:i,since:1,until:expiry,retired:false});
            i = i+1;
        };
        move_to(a, Institution {charter,generation:1,status:0,expiry,members,history:vector[],
            motions:vector[],next:0,capital:coin::withdraw<Libra2Coin>(a,capital),earnings:coin::zero(),
            contributed:capital,protected,revenue:0,distributed:0,budget,spent:0,held:0,threshold,
            mandates:vector[],jobs:vector[],open:0});
    }

    /// Controller proposes. Guardian must independently ratify the exact motion.
    /// 1 appoint, 2 retire, 3 amend, 4 suspend, 5 resume, 6 wind down, 7 distribute.
    public entry fun propose(a:&signer, org:address, g:u64, kind:u64, value:u64,
        candidate:address, commitment:vector<u8>, until:u64) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        assert!(o.generation==g && o.status!=3 && eligible(o,1,address_of(a)),E_AUTH);
        assert!(kind>=1 && kind <= 7 && until>now_seconds() && until <= o.expiry, E_TERMS);
        assert!(vector::is_empty(&o.motions),E_BUSY);
        o.next=o.next+1;
        vector::push_back(&mut o.motions,Motion {number:o.next,kind,value,candidate,commitment,
            until,ready:now_seconds()+1,generation:g});
    }
    public entry fun reject(a:&signer, org:address, number:u64) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        let m=vector::pop_back(&mut o.motions);
        assert!(m.number==number && (eligible(o,2,address_of(a)) || now_seconds()>=m.until),E_AUTH);
    }
    public entry fun ratify(a:&signer, org:address, number:u64) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        let m=vector::pop_back(&mut o.motions);
        assert!(eligible(o,2,address_of(a)) && m.number==number && o.generation==m.generation,E_AUTH);
        assert!(now_seconds()>=m.ready && now_seconds() < m.until, E_STALE);
        let k=m.kind;
        assert!(o.status < 2 || k==7,E_STALE);
        if (k==1 || k==2) {
            let r=m.value;
            assert!(r < 7 && r!=1 && r!=2 && (k==1 || r>3),E_ROLE);
            let old=*vector::borrow(&o.members,r);
            vector::push_back(&mut o.history,old);
            if (k==1) {
                external(o,m.candidate);
                *vector::borrow_mut(&mut o.members,r)=Member{who:m.candidate,role:r,since:o.generation+1,
                    until:o.expiry,retired:false};
            } else {
                vector::borrow_mut(&mut o.members,r).retired=true;
            }
        } else if (k==3) {
            assert!(vector::length(&m.commitment)==32 && m.value>=o.spent+o.held,E_LIMIT);
            o.charter=m.commitment;
            o.budget=m.value;
        } else if (k==4) { o.status=1 }
        else if (k==5) { o.status=0 }
        else if (k==6) { o.status=2 }
        else {
            assert!(o.status==2 && o.held==0 && o.open==0,E_PENDING);
            // Charter fixes residual recipient to the original capital account.
            o.distributed=coin::value(&o.capital)+coin::value(&o.earnings);
            coin::deposit(org,coin::extract_all(&mut o.capital));
            coin::deposit(org,coin::extract_all(&mut o.earnings));
            o.status=3;
        };
        o.generation=o.generation+1;
    }

    /// Depth one only. The immutable parent is this org's LBT operating
    /// budget. Version and index together identify a grant. No subdelegation.
    public entry fun grant(a:&signer,org:address,g:u64,role:u64,party:address,kind:u64,
        single:u64,ceiling:u64,until:u64) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        active(o,g);
        assert!(eligible(o,1,address_of(a)) && (role==5 || role==6),E_AUTH);
        let who=vector::borrow(&o.members,role).who;
        assert!(eligible(o,role,who),E_ROLE);
        if (kind==1) {external(o,party)}
        else {assert!((kind==2 && eligible(o,4,party)) || (kind==3 && eligible(o,3,party)),E_ROLE)};
        assert!(single>0 && single <= ceiling && ceiling <= o.budget && until <= o.expiry && until>now_seconds(),E_LIMIT);
        vector::push_back(&mut o.mandates,Authority{agent:who,generation:g,beneficiary:party,operation:kind,
            single,ceiling,used:0,until,revoked:false});
    }
    public entry fun revoke(a:&signer,org:address,index:u64) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        assert!(o.status < 2 && eligible(o,1,address_of(a)),E_AUTH);
        vector::borrow_mut(&mut o.mandates,index).revoked=true;
    }
    fun lookup(o:&Institution,id:&vector<u8>):u64 {
        let i=0;
        while (i < vector::length(&o.jobs)) {
            if (&vector::borrow(&o.jobs,i).id==id) return i;
            i=i+1;
        };
        i
    }
    fun insert(o:&mut Institution,id:vector<u8>,kind:u64,actor:address,party:address,price:u64,deadline:u64) {
        assert!(price>0 && deadline>now_seconds() && deadline <= o.expiry && vector::length(&id)==32,E_TERMS);
        assert!(lookup(o,&id)==vector::length(&o.jobs) && vector::length(&o.jobs) < 128,E_BUSY);
        vector::push_back(&mut o.jobs,Job{id,generation:o.generation,kind,actor,party,price,deadline,result:vector[],state:0});
        o.open=o.open+1;
    }
    /// Sales use dual consent. A planner can quote but never debit a buyer.
    public entry fun offer(a:&signer,org:address,g:u64,id:vector<u8>,buyer:address,price:u64,deadline:u64) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        active(o,g);
        external(o,buyer);
        assert!(eligible(o,0,address_of(a)),E_AUTH);
        insert(o,id,0,address_of(a),buyer,price,deadline);
    }
    public entry fun reserve(a:&signer,org:address,g:u64,id:vector<u8>,grant_id:u64,price:u64,deadline:u64) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        active(o,g);
        assert!(transaction_context::gas_unit_price()*transaction_context::max_gas_amount() <= 20000000,E_LIMIT);
        let m=vector::borrow_mut(&mut o.mandates,grant_id);
        assert!(m.generation==g && !m.revoked && m.agent==address_of(a) && deadline <= m.until,E_AUTH);
        assert!(price <= m.single && price+m.used <= m.ceiling,E_LIMIT);
        m.used=m.used+price;
        let party=m.beneficiary;
        let kind=m.operation;
        assert!(price+o.held+o.spent <= o.budget && price+o.held <= coin::value(&o.earnings),E_LIMIT);
        o.held=o.held+price;
        insert(o,id,kind,address_of(a),party,price,deadline);
    }
    /// 0 pending, 1 verified, 2 settled, 3 cancelled, 4 quarantined, 5 approved.
    public entry fun verify(a:&signer,org:address,id:vector<u8>,result:vector<u8>) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        let i=lookup(o,&id);
        assert!(eligible(o,3,address_of(a)),E_AUTH);
        let j=vector::borrow_mut(&mut o.jobs,i);
        assert!(j.state==0 && vector::length(&result)==32 && now_seconds() < j.deadline,E_TERMS);
        // A verifier cannot certify its own compensation.
        assert!(j.party!=address_of(a), E_ROLE);
        j.result=result;
        j.state=1;
    }
    public entry fun approve(a:&signer,org:address,id:vector<u8>,result:vector<u8>) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        let i=lookup(o,&id);
        assert!(eligible(o,1,address_of(a)) && vector::length(&result)==32,E_AUTH);
        let j=vector::borrow_mut(&mut o.jobs,i);
        assert!(j.kind>0 && now_seconds() < j.deadline,E_TERMS);
        if (j.kind==3) {assert!(j.state==0,E_BUSY);j.result=result}
        else {assert!(j.state==1 && j.result==result,E_BUSY)};
        j.state=5;
    }
    public entry fun pay(a:&signer,org:address,id:vector<u8>,price:u64,result:vector<u8>) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        let i=lookup(o,&id);
        let j=vector::borrow_mut(&mut o.jobs,i);
        assert!(j.party==address_of(a) && j.kind==0 && j.price==price && j.result==result,E_AUTH);
        assert!(j.state==1 && now_seconds() < j.deadline,E_BUSY);
        j.state=2;
        o.open=o.open-1;
        coin::merge(&mut o.earnings,coin::withdraw<Libra2Coin>(a,price));
        o.revenue=o.revenue+price;
    }
    /// Anyone can relay a fully authorized payment. Never release a verified
    /// payable simply because a timeout or a management change occurred.
    public entry fun settle(_relay:&signer,org:address,id:vector<u8>) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        let i=lookup(o,&id);
        let j=vector::borrow_mut(&mut o.jobs,i);
        assert!(j.kind>0 && (j.state==5 || (j.state==1 && j.price <= o.threshold)),E_AUTH);
        j.state=2;
        o.held=o.held-j.price;
        o.spent=o.spent+j.price;
        o.open=o.open-1;
        coin::deposit(j.party,coin::extract(&mut o.earnings,j.price));
    }
    public entry fun quarantine(a:&signer,org:address,id:vector<u8>) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        assert!(eligible(o,2,address_of(a)),E_AUTH);
        let i=lookup(o,&id);
        let j=vector::borrow_mut(&mut o.jobs,i);
        assert!(j.state==0,E_BUSY);
        j.state=4;
    }
    public entry fun expire(_relay:&signer,org:address,id:vector<u8>) acquires Institution {
        let o=borrow_global_mut<Institution>(org);
        let i=lookup(o,&id);
        let j=vector::borrow_mut(&mut o.jobs,i);
        assert!(now_seconds()>=j.deadline && (j.state==0 || (j.state==1 && j.kind==0)),E_PENDING);
        j.state=3;
        if (j.kind>0) o.held=o.held-j.price;
        o.open=o.open-1;
    }
}
