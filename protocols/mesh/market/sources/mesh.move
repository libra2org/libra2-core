// SPDX-License-Identifier: Apache-2.0
/// Chain 4 deployment. A group is a set of independently deliverable tickets.
/// Marginal obligations never exceed the real coins locked by the customer.
module institution::lot {
    use std::signer::address_of;
    use std::vector;
    use libra2_framework::coin::{Self, Coin};
    use libra2_framework::libra2_coin::Libra2Coin;
    use libra2_framework::chain_id;
    use libra2_framework::timestamp::now_seconds;
    const AUTH: u64 = 1;
    const STATE: u64 = 2;
    const MONEY: u64 = 3;
    const PROOF: u64 = 4;
    const TERM: u64 = 5;
    const CAPACITY: u64 = 6;

    // Fixed-width masks address at most sixteen tickets. No caller-supplied payees.
    struct Market has key {
        pin: vector<u8>, charter: vector<u8>, roles: vector<address>, writer: address,
        tick:u64, cycle:u64, stage:u64, revision:u64, customer:u64, machine:u64,
        n:u64, full:u64, price:u64, premium:u64, expiry:u64, scheduler:u64, planner:u64,
        allocated:u64, booked:u64, cut:u64, delivered:u64, archived:u64,
        verified:u64, inspected:u64, contested:u64, ready:u64, authorized:u64,
        consumed:u64, paid:u64, good:u64, claim_value:u64, recovered:u64,
        check_gas:u64, rescue_gas:u64, bars:u64, pieces:u64, used:u64,
        slots:u64, income:u64, expenditure:u64, fuel:u64,
        cash:Coin<Libra2Coin>, claim:Coin<Libra2Coin>, demand:Coin<Libra2Coin>,
        costs:Coin<Libra2Coin>, stock:vector<u64>, graph:vector<u8>, material:vector<u8>,
        schedule:vector<u8>, receipt:vector<u8>
    }
    fun role(m:&Market,i:u64):address { *vector::borrow(&m.roles,i) }
    fun step(m:&mut Market,s:&signer,id:u64,k:u64) {
        assert!(m.cycle==k && m.stage!=12, STATE);
        assert!(role(m,id)==address_of(s),AUTH);
        m.writer=address_of(s);m.tick=m.tick+1;
    }
    fun bits(n:u64):u64 { (1 << (n as u8))-1 }
    fun digest(h:&vector<u8>) {assert!(vector::length(h)==32, PROOF)}
    fun fresh(m:&Market) {assert!(m.stage==2 && now_seconds()<=m.expiry,TERM)}
    public entry fun form(s:&signer,pin:vector<u8>,charter:vector<u8>,roles:vector<address>) {
        assert!(chain_id::get()==4 && address_of(s)==@institution,AUTH);
        digest(&pin);digest(&charter);
        assert!(vector::length(&roles)==19,AUTH);
        let i=0;
        while(i < 19) {
            let addr=*vector::borrow(&roles,i);
            let (_,first)=vector::index_of(&roles,&addr);
            assert!(i==first && addr!=@0x0 && addr!=@institution,AUTH);i=i+1;
        };
        move_to(s,Market{pin,charter,roles,writer:address_of(s),
            tick:1,cycle:0,stage:0,revision:0,customer:0,machine:0,n:0,full:0,price:0,premium:0,expiry:0,scheduler:7,planner:15,
            allocated:0,booked:0,cut:0,delivered:0,archived:0,verified:0,inspected:0,contested:0,ready:0,authorized:0,
            consumed:0,paid:0,good:0,claim_value:0,recovered:0,check_gas:0,rescue_gas:0,bars:0,pieces:0,used:0,slots:64,
            income:0,expenditure:0,fuel:0,cash:coin::withdraw<Libra2Coin>(s,4000000),
            claim:coin::withdraw<Libra2Coin>(s,240000),demand:coin::zero(),costs:coin::zero(),
            stock:vector[16,16,16],graph:vector[],material:vector[],schedule:vector[],receipt:vector[]});
    }
    public entry fun open(s:&signer,k:u64,id:u64,n:u64,supplier:u64,price:u64,premium:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,id,k);
        assert!(id>=1 && id<=3 && m.stage==0 && k<=11,AUTH);
        assert!(n>0 && n<=16 && supplier>=4 && supplier<=6,CAPACITY);
        assert!(price>=700000 && price<=1000000 && premium<=12000,MONEY);
        digest(&h);
        let units=if(k==1){assert!(n==2 && id==1,STATE);1}else n;
        coin::merge(&mut m.demand,coin::withdraw<Libra2Coin>(s,units*price));
        m.customer=id;m.n=n;m.full=bits(n);m.machine=supplier;m.price=price;m.premium=premium;
        m.graph=h;m.expiry=now_seconds()+600;m.stage=1;
        m.allocated=0;m.booked=0;m.cut=0;m.delivered=0;m.archived=0;m.verified=0;
        m.inspected=0;m.contested=0;m.ready=0;m.authorized=0;m.consumed=0;m.paid=0;
        m.good=0;m.claim_value=0;m.recovered=0;m.check_gas=0;m.rescue_gas=0;
        m.material=vector[];m.schedule=vector[];m.receipt=vector[];
    }
    public entry fun join(s:&signer,k:u64,h:vector<u8>,price:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);step(m,s,2,k);
        assert!(k==1 && m.stage==1 && m.price==price && h==m.graph && coin::value(&m.demand)==price,AUTH);
        coin::merge(&mut m.demand,coin::withdraw<Libra2Coin>(s,price));
    }
    public entry fun back(s:&signer,k:u64,h:vector<u8>,bond:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,0,k);
        assert!(m.stage==1 && h==m.graph && now_seconds()<=m.expiry,STATE);
        assert!(coin::value(&m.demand)==m.n*m.price,MONEY);
        assert!(bond>=25000 && bond<=900000 && coin::value(&m.cash)>=3200000+bond*m.n,MONEY);
        coin::merge(&mut m.costs,coin::extract(&mut m.cash,bond*m.n));
        m.stage=2;
    }
    public entry fun cancel(s:&signer,k:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let id=m.customer;step(m,s,id,k);
        assert!(m.stage==1 || (m.stage==2 && m.cut==0 && m.delivered==0 && now_seconds()>m.expiry),TERM);
        if(m.allocated>0){
            let x=vector::borrow_mut(&mut m.stock,m.machine-4);*x=*x+m.allocated;
        };
        m.slots=m.slots+m.booked;
        if(k==1 && coin::value(&m.demand)>m.price){
            let amt=m.price;coin::deposit(role(m,2),coin::extract(&mut m.demand,amt));
        };
        coin::deposit(role(m,id),coin::extract_all(&mut m.demand));
        coin::merge(&mut m.cash,coin::extract_all(&mut m.costs));
        m.stage=0;m.cycle=k+1;
    }
    public entry fun allocate(s:&signer,k:u64,h:vector<u8>,bars:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let id=m.machine;step(m,s,id,k);fresh(m);
        assert!(m.graph==h && m.allocated==0 && bars==(m.n+1)/2,CAPACITY);
        let x=vector::borrow_mut(&mut m.stock,id-4);assert!(*x>=bars,CAPACITY);
        *x=*x-bars;m.allocated=bars;
    }
    public entry fun book(s:&signer,k:u64,h:vector<u8>,units:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let id=m.scheduler;step(m,s,id,k);fresh(m);
        assert!(m.graph==h && m.booked==0 && units==m.n && units<=m.slots,CAPACITY);
        m.slots=m.slots-units;m.booked=units;
    }
    public entry fun cut(s:&signer,k:u64,h:vector<u8>,pieces:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let id=m.machine;step(m,s,id,k);fresh(m);digest(&h);
        assert!(m.allocated>0 && m.booked==m.n && m.cut==0, STATE);
        assert!(pieces>0 && pieces+m.n<=100*m.allocated,PROOF);
        m.material=h;m.cut=1;m.pieces=m.pieces+pieces;m.used=m.used+m.n;m.bars=m.bars+m.allocated;
    }
    // No new debit. Substitution only to an alternate admitted by the charter.
    public entry fun replace(s:&signer,k:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,0,k);fresh(m);
        assert!(h==m.graph && m.cut==1 && m.scheduler==7 && m.delivered==0,STATE);
        m.scheduler=8;m.recovered=1;
    }
    public entry fun rotate(s:&signer,k:u64,revision:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,0,k);fresh(m);
        assert!(m.verified==0 && m.revision==0 && revision==1,AUTH);m.revision=revision;
    }
    public entry fun deliver(s:&signer,k:u64,h:vector<u8>,score:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let id=m.scheduler;step(m,s,id,k);fresh(m);digest(&h);
        assert!(m.cut==1 && m.delivered==0 && score>0 && score<=10000,PROOF);
        m.delivered=1;m.schedule=h;m.good=score;
    }
    public entry fun archive(s:&signer,k:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,17,k);fresh(m);digest(&h);
        assert!(m.delivered==1 && m.archived==0,STATE);
        m.receipt=h;m.archived=1;
    }
    public entry fun verify(s:&signer,k:u64,r:u64,h:vector<u8>,score:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let id=9+m.revision;step(m,s,id,k);fresh(m);
        assert!(r==m.revision && m.archived==1 && m.verified==0 && h==m.receipt,PROOF);
        m.verified=1;m.claim_value=score;
    }
    public entry fun inspect(s:&signer,k:u64,h:vector<u8>,score:u64,objection:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,11,k);fresh(m);
        assert!(h==m.receipt && m.verified==1 && m.inspected==0 && score==m.good,PROOF);
        assert!(objection==if(score==m.claim_value) 0 else 1,PROOF);
        m.inspected=1;m.contested=objection;
    }
    public entry fun standby(s:&signer,k:u64,h:vector<u8>,until:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,12,k);fresh(m);
        assert!(m.inspected==1 && m.ready==0 && m.receipt==h,STATE);
        assert!(now_seconds()<=until && until<=m.expiry,TERM);
        m.ready=1;
    }
    // Director verifies certified transaction fees, bounded by the accepted maxima.
    public entry fun attest(s:&signer,k:u64,a:u64,b:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,0,k);fresh(m);
        assert!(m.ready==1 && m.authorized==0 && h==m.receipt,STATE);
        assert!(a<=10000 && b<=10000,MONEY);
        m.check_gas=a;m.rescue_gas=b;m.authorized=1;
    }
    // A disputed line retains the original cut and the other tickets' payments.
    public entry fun correct(s:&signer,k:u64,r:u64,h:vector<u8>,score:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let id=9+m.revision;step(m,s,id,k);
        assert!(m.stage==2 && r==m.revision && m.contested==1 && m.good==score &&
            m.claim_value!=score && m.receipt==h,PROOF);
        m.claim_value=score;
    }
    public entry fun resolve(s:&signer,k:u64,score:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,12,k);
        assert!(m.stage==2 && m.contested==1 && m.good==score && m.claim_value==score && h==m.receipt && m.authorized==1,PROOF);
        m.contested=0;m.claim_value=score;
    }
    fun eligible(m:&Market,mask:u64) {
        assert!(m.stage==2 && mask>0 && mask<=m.full && m.authorized==1,STATE);
        assert!((mask & m.contested)==0,PROOF)
    }
    public entry fun consume(s:&signer,k:u64,mask:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let id=if(k==1){assert!(mask==1 || mask==2,AUTH);mask}else m.customer;
        step(m,s,id,k);eligible(m,mask);
        assert!(m.receipt==h && (mask & m.consumed)==0,PROOF);
        m.consumed=m.consumed | mask;
    }
    fun pay(m:&mut Market,id:u64,amount:u64) {
        let addr=role(m,id);
        coin::deposit(addr,coin::extract(&mut m.demand,amount));
        m.expenditure=m.expenditure+amount;
    }
    public entry fun settle(s:&signer,k:u64,mask:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let relay=if(address_of(s)==role(m,13)) 13 else 14;
        step(m,s,relay,k);eligible(m,mask);
        assert!((m.consumed & mask)==mask && (mask & m.paid)==0,STATE);
        let n=0;let v=mask;
        while(v>0){n=n+(v & 1);v=v >> 1;};
        let extra=mask & 1;
        let a=m.machine;let b=m.scheduler;let p=m.planner;let r=9+m.revision;
        let before=m.expenditure;
        let base=142000+m.premium;
        let watch=n*54000+extra*m.check_gas;
        let rescue=n*45000+extra*(m.rescue_gas+15000*m.recovered);
        if(m.recovered==1 && extra==1){pay(m,7,60000)};
        pay(m,a,base*n);pay(m,b,115000*n);pay(m,p,36000*n);pay(m,r,82000*n);
        pay(m,11,watch);pay(m,12,rescue);pay(m,17,32000*n);pay(m,relay,55000*n);
        let amount=m.price*n;
        let cost=m.expenditure-before;
        assert!(amount>=cost+25000*n,MONEY);
        coin::deposit(role(m,0),coin::extract(&mut m.demand,25000*n));
        m.fuel=m.fuel+25000*n;
        coin::merge(&mut m.cash,coin::extract(&mut m.demand,amount-cost-25000*n));
        m.income=m.income+amount;m.paid=m.paid | mask;
        if(m.paid==m.full){
            assert!(coin::value(&m.demand)==0 && m.contested==0,MONEY);
            coin::merge(&mut m.cash,coin::extract_all(&mut m.costs));
            m.planner=16;m.cycle=k+1;m.stage=0;
        }
    }
    public entry fun wind(s:&signer,k:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);step(m,s,0,k);
        assert!(m.stage==0 && coin::value(&m.demand)==0 && coin::value(&m.costs)==0, STATE);m.stage=12
    }
}
