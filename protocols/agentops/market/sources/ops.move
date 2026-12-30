// SPDX-License-Identifier: Apache-2.0
/// Disposable chain 4. Exactly one live order. Replacement inherits no mandate.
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

    // 0 steward, 1..3 customers, 4..6 machines, 7 departing operator,
    // 8 continuing provider, 9 competitor, 10..16 delegated review keys,
    // 17 independent challenger, 18 recovery agent.
    struct Market has key {
        pin: vector<u8>, charter: vector<u8>, roles: vector<address>, writer: address,
        tick: u64, cycle: u64, stage: u64, revision: u64, customer: u64,
        machine: u64, provider: u64, production: u64, fee: u64, expiry: u64,
        a: u64, b: u64, c: u64, result: u64, dissent: u64,
        cash: Coin<Libra2Coin>, frozen: Coin<Libra2Coin>, claim: Coin<Libra2Coin>,
        demand: Coin<Libra2Coin>, costs: Coin<Libra2Coin>, income: u64,
        expenditure: u64, services: u64, fuel: u64, issued: u64, used: u64,
        stock: vector<u64>, contract: vector<u8>, receipt: vector<u8>
    }
    fun role(m:&Market,i:u64):address { *vector::borrow(&m.roles,i) }
    fun step(m:&mut Market,s:&signer,id:u64,t:u64) {
        assert!(m.tick==t && m.stage < 12,STATE);
        assert!(role(m,id)==address_of(s),AUTH);
        m.writer=address_of(s);
        m.tick=t+1;
    }
    public entry fun form(s:&signer,pin:vector<u8>,charter:vector<u8>,roles:vector<address>) {
        assert!(chain_id::get()==4 && address_of(s)==@institution,AUTH);
        assert!(vector::length(&roles)==19 && vector::length(&pin)==32 && vector::length(&charter)==32,AUTH);
        let i=0;
        while(i < 19) {
            let addr=*vector::borrow(&roles,i);
            let (_,first)=vector::index_of(&roles,&addr);
            assert!(i==first && addr!=@0x0 && addr!=@institution,AUTH);
            i=i+1;
        };
        move_to(s,Market{pin,charter,roles,writer:address_of(s),tick:1,cycle:0,stage:0,revision:0,customer:0,
            machine:0,provider:0,production:0,fee:0,expiry:0,a:0,b:0,c:0,result:0,dissent:0,
            cash:coin::withdraw<Libra2Coin>(s,4000000),frozen:coin::zero(),
            claim:coin::withdraw<Libra2Coin>(s,240000),demand:coin::zero(),costs:coin::zero(),
            income:0,expenditure:0,services:0,fuel:0,issued:4,used:0,
            stock:vector[1,1,2],contract:vector[],receipt:vector[]});
    }
    public entry fun restrict(s:&signer,t:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,0,t);
        assert!(m.stage==0,STATE);
        // Immobilize the surplus operator grant. Only 150,000 gross gas
        // octas remain before the first sale. No withdrawal capability.
        coin::merge(&mut m.frozen,coin::withdraw<Libra2Coin>(s,79850000));
        m.stage=1;
    }
    public entry fun order(s:&signer,t:u64,client:u64,x:u64,y:u64,z:u64,price:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,client,t);
        assert!(client>=1 && client<=3 && m.stage==1 && m.cycle < 4,AUTH);
        assert!(x>0 && x<=100 && y>0 && y<=100 && z>0 && z<=100 && price>=600000 && price<=1200000,MONEY);
        coin::merge(&mut m.demand,coin::withdraw<Libra2Coin>(s,price));
        m.customer=client; m.a=x;m.b=y;m.c=z;
        m.stage=2;m.expiry=now_seconds()+480;
    }
    fun check(m:&Market) { assert!(now_seconds()<=m.expiry,TERM) }
    fun quote(m:&mut Market,k:u64,p:u64,cost:u64,fee:u64,h:vector<u8>) {
        assert!(k>=4 && k<=6 && (m.stage==5 || *vector::borrow(&m.stock,k-4)>0) && p>=7 && p<=9,STATE);
        assert!(cost>=100000 && cost<=300000 && fee>=50000 && fee<=180000 &&
            m.services+fee<=640000 && cost+fee+100000 < coin::value(&m.demand),MONEY);
        assert!(vector::length(&h)==32,PROOF);
        m.machine=k;m.provider=p;m.production=cost;m.fee=fee;m.contract=h;
    }
    fun reserve(m:&mut Market) {
        let cost=m.production+m.fee;
        assert!(coin::value(&m.cash)>=3200000+cost,MONEY);
        coin::merge(&mut m.costs,coin::extract(&mut m.cash,cost));
        m.stage=4;
    }
    public entry fun accept(s:&signer,t:u64,k:u64,p:u64,cost:u64,fee:u64,h:vector<u8>,batch:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,0,t);check(m);assert!(m.stage==2,STATE);
        if (m.cycle==1 && coin::value(&m.frozen)==79850000) {
            coin::merge(&mut m.frozen,coin::withdraw<Libra2Coin>(s,100000));
        };
        quote(m,k,p,cost,fee,h);m.stage=3;
        if(batch==1) reserve(m);
    }
    public entry fun fund(s:&signer,t:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,0,t);check(m);assert!(m.stage==3,STATE);reserve(m);
    }
    public entry fun cut(s:&signer,t:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let id=m.machine;step(m,s,id,t);check(m);assert!(m.stage==4 && m.contract==h,STATE);
        let n=vector::borrow_mut(&mut m.stock,m.machine-4);
        *n=*n-1;m.used=m.used+1;m.stage=5;
    }
    public entry fun replace(s:&signer,t:u64,p:u64,fee:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,0,t);check(m);
        assert!(m.stage==5 && m.provider==7 && p!=7 && fee>=m.fee,STATE);
        let delta=fee-m.fee;
        assert!(coin::value(&m.cash)>=3200000+delta,MONEY);
        coin::merge(&mut m.costs,coin::extract(&mut m.cash,delta));
        let k=m.machine;let v=m.production;quote(m,k,p,v,fee,h);
    }
    // Three independent operations on two identical stations. Enumerating
    // the three possible singletons gives the exact optimal makespan.
    fun load(x:u64,y:u64,z:u64):u64 { if(x>y+z) x else y+z }
    fun valid(m:&Market,v:u64):bool {
        let x=load(m.a,m.b,m.c);let y=load(m.b,m.c,m.a);let z=load(m.c,m.a,m.b);
        (v==x || v==y || v==z) && v<=x && v<=y && v<=z
    }
    public entry fun deliver(s:&signer,t:u64,result:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let id=m.machine;step(m,s,id,t);check(m);
        assert!(m.stage==5 && valid(m,result),PROOF);m.result=result;m.stage=6;
    }
    public entry fun rotate(s:&signer,t:u64,rev:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,8,t);assert!(rev==m.revision+1 && rev<=7,AUTH);m.revision=rev;
    }
    fun credential(m:&Market):u64 {
        if(m.provider==8 && m.revision>0) 9+m.revision else m.provider
    }
    public entry fun review(s:&signer,t:u64,rev:u64,out:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let id=credential(m);step(m,s,id,t);check(m);
        assert!(rev==m.revision && m.stage==6 && out==m.result && vector::length(&h)==32,PROOF);
        m.receipt=h;m.stage=7;
    }
    public entry fun challenge(s:&signer,t:u64,out:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,17,t);assert!(m.stage==7 && out>0 && out<=300,PROOF);
        m.dissent=out;m.stage=8;
    }
    public entry fun resolve(s:&signer,t:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,18,t);assert!(m.stage==8 && valid(m,m.result) && h==m.receipt,PROOF);
        m.stage=9;
    }
    public entry fun consume(s:&signer,t:u64,result:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let id=m.customer;step(m,s,id,t);
        assert!(m.stage==9 && result==m.result && h==m.receipt,PROOF);m.stage=10;
    }
    fun pay(m:&mut Market) {
        let sum=coin::value(&m.demand);
        assert!(sum>0 && m.stage==10 && coin::value(&m.costs)==m.production+m.fee,MONEY);
        let machine=role(m,m.machine);let provider=role(m,m.provider);let manager=role(m,0);
        coin::deposit(machine,coin::extract(&mut m.costs,m.production));
        coin::deposit(provider,coin::extract_all(&mut m.costs));
        // Transfer gas working capital directly from realized receipts.
        coin::deposit(manager,coin::extract(&mut m.demand,110000));
        coin::merge(&mut m.cash,coin::extract_all(&mut m.demand));
        m.income=m.income+sum;m.fuel=m.fuel+110000;
        m.expenditure=m.expenditure+m.production+m.fee;
        m.services=m.services+m.fee;m.cycle=m.cycle+1;m.stage=1;
    }
    public entry fun settle(s:&signer,t:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,18,t);pay(m);
    }
    public entry fun expire(s:&signer,t:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,18,t);
        assert!(m.stage>=2 && m.stage<=4 && now_seconds()>m.expiry,TERM);
        let client=role(m,m.customer);
        coin::deposit(client,coin::extract_all(&mut m.demand));
        coin::merge(&mut m.cash,coin::extract_all(&mut m.costs));m.stage=1;
    }
    public entry fun wind(s:&signer,t:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        step(m,s,0,t);assert!(m.stage==1 && coin::value(&m.costs)==0 && coin::value(&m.demand)==0,STATE);
        m.stage=12;
    }
}
