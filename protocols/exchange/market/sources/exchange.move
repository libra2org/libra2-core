/// Disposable chain-4 market. Negotiation and verification run off the validators.
/// The signed terms commit the requirement, rate, expiry and delivery criteria.
module institution::exchange {
    use std::signer::address_of;
    use std::vector;
    use libra2_framework::coin::{Self, Coin};
    use libra2_framework::libra2_coin::Libra2Coin;
    use libra2_framework::timestamp::now_seconds;
    use libra2_framework::chain_id;

    const AUTH: u64 = 1;
    const LIMIT: u64 = 2;
    const STALE: u64 = 3;
    const OPEN: u64 = 4;
    const BAD: u64 = 5;
    const MISSING: u64 = 6;

    // 1 funded, 2 delivered, 3 approved, 4 paid, 5 contested, 6 refunded.
    struct Order has store, drop {
        id: vector<u8>, terms: vector<u8>, artifact: vector<u8>, proof: vector<u8>,
        seller: address, reviewer: address, customer: address, generation: u64,
        price: u64, fee: u64, due: u64, stage: u64, from_revenue: u64,
        payment: u64, sale: u64, capability: u64
    }
    struct Book has key {
        control: address, governors: vector<address>, votes: vector<address>,
        generation: u64, nominee: address, ready: u64, valid: u64,
        principal: Coin<Libra2Coin>, income: Coin<Libra2Coin>,
        protected: u64, ceiling: u64, pending: u64, spent: u64, held: u64,
        vendor_limit: u64, capability_limit: u64, verification: u64,
        active: bool, stopped: bool, orders: vector<Order>, catalog: vector<u8>
    }
    fun same_hash(v: &vector<u8>) { assert!(vector::length(v)==32, BAD) }
    public entry fun found(a:&signer, control:address, governors:vector<address>,
        capital:u64, protected:u64, ceiling:u64, pending:u64, vendor_limit:u64,
        capability_limit:u64, verification:u64) {
        assert!(chain_id::get()==4 && vector::length(&governors)==3, BAD);
        assert!(control!=@0x0 && capital>=protected && protected>0 && pending<=ceiling &&
            verification<=pending && capability_limit<=ceiling && vendor_limit<=ceiling, LIMIT);
        let i=0;
        while (i < 3) {
            let m=*vector::borrow(&governors,i);
            assert!(m!=@0x0 && m!=control && m!=address_of(a), AUTH);
            let j=0;
            while (j < i) {
                assert!(m!=*vector::borrow(&governors,j),AUTH);
                j+=1;
            };
            i+=1;
        };
        move_to(a,Book { control,governors,votes:vector[],generation:1,nominee:@0x0,
            ready:0,valid:0,principal:coin::withdraw<Libra2Coin>(a,capital),income:coin::zero(),
            protected,ceiling,pending,spent:0,held:0,vendor_limit,capability_limit,verification,
            active:true,stopped:false,orders:vector[],catalog:vector[] });
    }
    public entry fun catalog(a:&signer, org:address, revision:u64, commitment:vector<u8>) acquires Book {
        let b=borrow_global_mut<Book>(org);
        assert!(b.active && !b.stopped && b.generation==revision && address_of(a)==b.control, AUTH);
        same_hash(&commitment);
        b.catalog=commitment;
    }
    // Each vote is a distinct native signature. Owners cannot replace the controller alone.
    public entry fun vote(a:&signer, org:address, revision:u64, replacement:address) acquires Book {
        let b=borrow_global_mut<Book>(org);
        let who=address_of(a);
        assert!(b.active && b.generation==revision && vector::contains(&b.governors,&who), AUTH);
        assert!(replacement!=b.control && replacement!=@0x0 &&
            !vector::contains(&b.governors,&replacement), BAD);
        if (b.valid<=now_seconds()) {
            b.nominee=replacement;
            b.votes=vector[];
            b.valid=now_seconds()+90;
            b.ready=0;
        };
        assert!(b.nominee==replacement && !vector::contains(&b.votes,&who), STALE);
        vector::push_back(&mut b.votes,who);
        if (vector::length(&b.votes)==2) { b.ready=now_seconds()+3 };
    }
    public entry fun restrict(a:&signer, org:address) acquires Book {
        let b=borrow_global_mut<Book>(org);
        assert!(address_of(a)==org && b.active,AUTH);
        b.stopped=true;
        b.generation+=1;
        b.valid=0;
        b.votes=vector[];
    }
    public entry fun succeed(_a:&signer,org:address,revision:u64) acquires Book {
        let b=borrow_global_mut<Book>(org);
        assert!(b.active && b.generation==revision && vector::length(&b.votes)>=2 &&
            now_seconds()>=b.ready && now_seconds() < b.valid, STALE);
        b.control=b.nominee;
        b.votes=vector[];
        b.valid=0;
        b.stopped=false;
        b.generation+=1;
    }
    fun find(b:&Book,id:&vector<u8>):u64 {
        let n=vector::length(&b.orders);
        let i=0;
        while(i < n){
            if (&vector::borrow(&b.orders,i).id==id) {return i};
            i+=1;
        };
        abort MISSING
    }
    public entry fun reserve(a:&signer,org:address,revision:u64,id:vector<u8>,terms:vector<u8>,
        seller:address,reviewer:address,customer:address,capability:u64,price:u64,fee:u64,due:u64)
        acquires Book {
        same_hash(&id);
        same_hash(&terms);
        assert!(exists<Book>(seller) && exists<Book>(reviewer),AUTH);
        assert!(seller!=reviewer && seller!=org && reviewer!=org && customer!=org &&
            customer!=seller && customer!=reviewer && customer!=@0x0,AUTH);
        let b=borrow_global_mut<Book>(org);
        assert!(b.active && !b.stopped && b.generation==revision &&
            address_of(a)==b.control && seller!=b.control && reviewer!=b.control, AUTH);
        assert!(due>now_seconds() && due<=now_seconds()+600 &&
            price>0 && fee>0 && fee<=b.verification && capability>0 && capability<=5, BAD);
        let total=price+fee;
        assert!(b.held+total<=b.pending && b.held+total+b.spent<=b.ceiling, LIMIT);
        let n=vector::length(&b.orders);
        assert!(n < 256,LIMIT);
        let i=0;
        let vendor=price;
        let skill=total;
        let reserved=0;
        let review=fee;
        while(i < n){
            let r=vector::borrow(&b.orders,i);
            assert!(r.id!=id,STALE);
            if (r.stage!=6) {
                if(r.seller==seller){vendor+=r.payment};
                if(r.capability==capability){skill+=r.payment+r.fee};
                if(r.stage!=4){
                    reserved+=r.from_revenue;
                    review+=r.fee;
                };
            };
            i+=1;
        };
        assert!(vendor<=b.vendor_limit && skill<=b.capability_limit && review<=b.verification,LIMIT);
        let free=coin::value(&b.income)-reserved;
        assert!(coin::value(&b.principal)+coin::value(&b.income)>=b.held+total+b.protected,LIMIT);
        b.held+=total;
        vector::push_back(&mut b.orders,Order{id,terms,artifact:vector[],proof:vector[],seller,
            reviewer,customer,generation:revision,capability,price,fee,due,stage:1,
            from_revenue:if (free < total) free else total,payment:price,sale:0});
    }
    public entry fun deliver(a:&signer, org:address,id:vector<u8>,terms:vector<u8>,artifact:vector<u8>)
        acquires Book {
        same_hash(&artifact);
        let b=borrow_global_mut<Book>(org);
        let i=find(b,&id);
        let r=vector::borrow_mut(&mut b.orders,i);
        assert!(r.stage==1 && r.seller==address_of(a) && r.terms==terms && now_seconds() < r.due, AUTH);
        r.artifact=artifact;
        r.stage=2;
    }
    public entry fun certify(a:&signer,org:address,id:vector<u8>,artifact:vector<u8>,proof:vector<u8>,amount:u64)
        acquires Book {
        same_hash(&proof);
        let b=borrow_global_mut<Book>(org);
        let i=find(b,&id);
        let r=vector::borrow_mut(&mut b.orders,i);
        assert!(r.stage==2 && r.reviewer==address_of(a) && r.artifact==artifact,AUTH);
        // Capability 4 is a divisible batch. Other agreements are all or nothing.
        assert!(amount==0 || amount==r.price || (r.capability==4 && amount < r.price),BAD);
        r.proof=proof;
        if(amount==0){ r.stage=5 } else {r.payment=amount;r.stage=3};
    }
    // Only the seller can waive a disputed claim. Inconclusive evidence stays locked.
    public entry fun cancel(a:&signer,org:address,id:vector<u8>) acquires Book {
        let b=borrow_global_mut<Book>(org);
        let i=find(b,&id);
        let r=vector::borrow_mut(&mut b.orders,i);
        assert!((r.stage==1 && (now_seconds()>=r.due || address_of(a)==r.seller)) ||
            (r.stage==5 && address_of(a)==r.seller),OPEN);
        r.stage=6;
        b.held-=r.price+r.fee;
    }
    public entry fun settle(_a:&signer,org:address,id:vector<u8>,terms:vector<u8>) acquires Book {
        let b=borrow_global_mut<Book>(org);
        let i=find(b,&id);
        let r=vector::borrow_mut(&mut b.orders,i);
        assert!(r.stage==3 && r.terms==terms, STALE);
        r.stage=4;
        let total=r.payment+r.fee;
        b.spent+=total;
        b.held-=r.price+r.fee;
        let use_income=if(r.from_revenue < total) r.from_revenue else total;
        let funds=coin::extract(&mut b.income,use_income);
        coin::merge(&mut funds,coin::extract(&mut b.principal,total-use_income));
        coin::deposit(r.reviewer,coin::extract(&mut funds,r.fee));
        coin::deposit(r.seller,funds);
    }
    public entry fun purchase(a:&signer,org:address,id:vector<u8>,artifact:vector<u8>,value:u64) acquires Book {
        let b=borrow_global_mut<Book>(org);
        let i=find(b,&id);
        let r=vector::borrow_mut(&mut b.orders,i);
        assert!(b.active && r.stage==4 && r.customer==address_of(a) && r.artifact==artifact && r.sale==0 && value>0, AUTH);
        r.sale=value;
        coin::merge(&mut b.income,coin::withdraw<Libra2Coin>(a,value));
    }
    public entry fun close(a:&signer) acquires Book {
        let org=address_of(a);
        let b=borrow_global_mut<Book>(org);
        assert!(b.active && b.held==0, OPEN);
        b.active=false;
        coin::deposit(org,coin::extract_all(&mut b.principal));
        coin::deposit(org,coin::extract_all(&mut b.income));
    }
}
