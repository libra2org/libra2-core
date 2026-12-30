// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
/// Disposable chain-4 charter. Each group contains nine separate rights.
/// A receipt includes (deployment, period, id, revision, terms, witness).
module institution::lot {
    use std::signer::address_of;
    use std::vector;
    use libra2_framework::coin::{Self, Coin};
    use libra2_framework::libra2_coin::Libra2Coin;
    use libra2_framework::timestamp::now_seconds;
    use libra2_framework::chain_id;

    const AUTH: u64 = 1;
    const STATE: u64 = 2;
    const CASH: u64 = 3;
    const PROOF: u64 = 4;
    const TIME: u64 = 5;
    const CAPACITY: u64 = 6;

    struct Right has store, drop, copy {
        state:u64, rev:u64, payer:u64, seller:u64, lane:u64, kind:u64,
        price:u64, fee:u64, until:u64, length:u64, score:u64, decision:u64,
        terms:vector<u8>, artifact:vector<u8>
    }
    struct Market has key {
        pin:vector<u8>, charter:vector<u8>, roles:vector<address>, writer:address,
        tick:u64, period:u64, active:u64, frozen:u64, generation:u64, admitted:u64,
        suspended:u64, earned:u64, paid:u64, refunds:u64, fees:u64, bars:u64, pieces:u64,
        cash:Coin<Libra2Coin>, claim:Coin<Libra2Coin>, escrow:Coin<Libra2Coin>, bonds:Coin<Libra2Coin>,
        stock:vector<u64>, busy:vector<u64>, items:vector<Right>
    }
    fun blank():Right {
        Right{state:0,rev:0,payer:0,seller:0,lane:0,kind:0,price:0,fee:0,until:0,length:0,
            score:0,decision:0,terms:vector[],artifact:vector[]}
    }
    fun role(m:&Market,n:u64):address{ *vector::borrow(&m.roles,n) }
    fun authorize(m:&mut Market,s:&signer,n:u64) {
        assert!(role(m,n)==address_of(s),AUTH);
        m.writer=address_of(s);m.tick=m.tick+1
    }
    fun buyer(m:&Market,id:u64):u64 {
        let x=id%3+1;
        if(x==1 && m.generation==1) 12 else x
    }
    fun manager(m:&Market):u64 { if(m.generation==0) 0 else 13 }
    fun bit(i:u64):u64 {assert!(i < 16,CAPACITY); 1 << (i as u8)}
    fun read(m:&Market,id:u64):Right {
        assert!(id/9==m.period && m.period < 8 && (m.period==0 || m.period>=6 || id%9 < 3),STATE);
        *vector::borrow(&m.items,id%9)
    }
    fun write(m:&mut Market,id:u64,r:Right){
        r.rev=r.rev+1;
        *vector::borrow_mut(&mut m.items,id%9)=r
    }
    fun verify_digest(h:&vector<u8>){assert!(vector::length(h)==32,PROOF)}
    fun supplier(m:&Market,n:u64){
        assert!(n>=4 && n<=7 && (m.admitted & bit(n))!=0,AUTH)
    }
    fun owner(m:&mut Market,s:&signer,id:u64,g:u64){
        assert!(m.generation==g,AUTH);
        let who=buyer(m,id);authorize(m,s,who)
    }
    public entry fun form(s:&signer,pin:vector<u8>,charter:vector<u8>,roles:vector<address>){
        assert!(chain_id::get()==4 && address_of(s)==@institution && vector::length(&roles)==19,AUTH);
        verify_digest(&pin);verify_digest(&charter);
        let i=0;
        while(i < 19){
            let addr=*vector::borrow(&roles,i);
            let (_,first)=vector::index_of(&roles,&addr);
            assert!(first==i && addr!=@0 && addr!=@institution,AUTH);
            i=i+1;
        };
        let items=vector[];
        while(vector::length(&items)<9)vector::push_back(&mut items,blank());
        move_to(s,Market{pin,charter,roles,writer:address_of(s),tick:1,period:0,active:0,
            frozen:0,generation:0,admitted:112,suspended:0,earned:0,paid:0,refunds:0,
            fees:0,bars:0,pieces:0,cash:coin::withdraw<Libra2Coin>(s,4000000),
            claim:coin::withdraw<Libra2Coin>(s,240000),escrow:coin::zero(),bonds:coin::zero(),
            stock:vector[32,32,32,0],busy:vector[0,0,0,0],items})
    }
    /// Admission authorizes exactly one additional address, without changing consensus membership.
    public entry fun admit(s:&signer,p:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        authorize(m,s,15);
        assert!(p==m.period && p>=2 && p < 8 && (m.admitted & 128)==0 && h==m.charter,AUTH);
        m.admitted=m.admitted | 128;*vector::borrow_mut(&mut m.stock,3)=32
    }
    public entry fun succeed(s:&signer,g:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        authorize(m,s,14);
        assert!(m.generation==0 && g==1 && m.active>0,AUTH);m.generation=1;m.admitted=m.admitted-16
    }
    public entry fun restrict(s:&signer,p:u64,flag:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        authorize(m,s,14);assert!(flag < 2 && p==m.period && p < 8,AUTH);m.suspended=flag
    }
    /// The entire maximum exercise price is funded now. No forecast enters this check.
    public entry fun order(s:&signer,id:u64,g:u64,n:u64,kind:u64,price:u64,fee:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        owner(m,s,id,g);supplier(m,n);
        let r=read(m,id);
        assert!(r.state==0 && m.frozen==0 && m.suspended==0,STATE);
        assert!(kind<=2 && price>=220000 && price<=650000 && fee<=50000 && (kind==2 || fee==0),CASH);
        verify_digest(&h);
        let total=price+fee;
        let bond=total/8;
        assert!(coin::value(&m.cash)>=3200000+bond && coin::balance<Libra2Coin>(address_of(s))>=3200000+total,CASH);
        coin::merge(&mut m.bonds,coin::extract(&mut m.cash,bond));
        coin::merge(&mut m.escrow,coin::withdraw<Libra2Coin>(s,total));
        m.active=m.active+1;r.state=1;r.payer=buyer(m,id);r.kind=kind;
        r.price=price;r.fee=fee;r.seller=n;r.terms=h;r.until=now_seconds()+180;
        write(m,id,r)
    }
    public entry fun abstain(s:&signer,id:u64,g:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);owner(m,s,id,g);
        let r=read(m,id);assert!(r.state==0 && m.frozen==0,STATE);
        r.state=13;write(m,id,r)
    }
    /// One bar and one exclusive lane per job. Only its owner can commit capacity.
    public entry fun book(s:&signer,id:u64,rev:u64,lane:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let r=read(m,id);supplier(m,r.seller);authorize(m,s,r.seller);
        assert!(r.state==1 && rev==r.rev && r.terms==h,STATE);
        assert!(now_seconds()<=r.until,TIME);
        let at=r.seller-4;
        let b=vector::borrow_mut(&mut m.busy,at);
        assert!(lane < 5 && (*b & bit(lane))==0,CAPACITY);
        *b=*b | bit(lane);
        let stock=vector::borrow_mut(&mut m.stock,at);
        assert!(*stock>0,CAPACITY);*stock=*stock-1;
        r.lane=lane;r.state=2;write(m,id,r)
    }
    public entry fun lock_window(s:&signer,p:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let who=manager(m);authorize(m,s,who);
        assert!(m.period==p && p < 8 && m.frozen==0,STATE);
        let count=if(p==0 || p>=6) 9 else 3;
        let i=0;
        while(i < count){
            let r=vector::borrow_mut(&mut m.items,i);
            assert!(r.state>=2,STATE);
            if(r.state==2){
                // The short window exists only in the unscored outage drill.
                r.until=now_seconds()+if(p==0 && i==0) 12 else 240;
                r.rev=r.rev+1;
            };
            i=i+1;
        };
        m.frozen=now_seconds()
    }
    fun free(m:&mut Market,r:&Right){
        let j=r.seller-4;
        let b=vector::borrow_mut(&mut m.busy,j);
        assert!((*b & bit(r.lane))!=0,CAPACITY);
        *b=*b-bit(r.lane);
        let x=vector::borrow_mut(&mut m.stock,j);*x=*x+1
    }
    /// Release a failed supplier's reversible hold. New seller must sign a new booking.
    public entry fun replace(s:&signer,id:u64,g:u64,n:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);owner(m,s,id,g);supplier(m,n);
        let r=read(m,id);verify_digest(&h);
        assert!(r.state==2 && (m.admitted & bit(r.seller))==0 && r.seller!=n && m.frozen>0 && now_seconds()>=m.frozen+12,STATE);
        free(m,&r);r.seller=n;r.state=1;r.terms=h;r.until=now_seconds()+180;r.lane=0;
        write(m,id,r)
    }
    public entry fun ready(s:&signer,id:u64,rev:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let r=read(m,id);supplier(m,r.seller);authorize(m,s,r.seller);
        assert!(r.rev==rev && r.state==2 && m.frozen>0 && now_seconds()<=r.until,STATE);
        r.state=if(r.kind==2) 3 else 4;
        // In the expiry drill the exercise clock starts on certified readiness.
        if(id==5){r.until=now_seconds()+12;};
        write(m,id,r)
    }
    public entry fun exercise(s:&signer,id:u64,g:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        owner(m,s,id,g);let r=read(m,id);
        assert!(r.state==3 && r.kind==2 && r.terms==h,STATE);
        assert!(now_seconds()<=r.until,TIME);
        r.state=4;write(m,id,r)
    }
    fun pay(m:&mut Market,n:u64,value:u64){
        let addr=role(m,n);
        coin::deposit(addr,coin::extract(&mut m.escrow,value))
    }
    fun close(m:&mut Market,r:&Right){
        coin::merge(&mut m.cash,coin::extract(&mut m.bonds,(r.price+r.fee)/8));
        m.active=m.active-1
    }
    /// A missed availability or delivery deadline returns all funds before irreversible work.
    public entry fun cancel(s:&signer,id:u64,g:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let r=read(m,id);
        if(now_seconds()<=r.until){
            owner(m,s,id,g);assert!(r.state==1 || r.state==3,STATE);
        }else{authorize(m,s,10)};
        assert!(r.state>=1 && r.state<=4,STATE);
        let payment=if(r.state==3 && (m.admitted & bit(r.seller))!=0) r.fee else 0;
        if(payment>0){pay(m,r.seller,payment);m.fees=m.fees+payment;};
        let refund=r.price+r.fee-payment;pay(m,r.payer,refund);
        m.refunds=m.refunds+refund;
        if(r.state>=2)free(m,&r);
        r.state=if(payment>0) 11 else 12;
        close(m,&r);write(m,id,r)
    }
    public entry fun deliver(s:&signer,id:u64,rev:u64,h:vector<u8>,length:u64,score:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let r=read(m,id);supplier(m,r.seller);authorize(m,s,r.seller);verify_digest(&h);
        assert!(r.state==4 && r.rev==rev && now_seconds()<=r.until,STATE);
        assert!(length>0 && length<=99 && score>0 && score<=1000,PROOF);
        r.state=5;r.length=length;r.artifact=h;r.score=score;
        m.bars=m.bars+1;m.pieces=m.pieces+length;write(m,id,r)
    }
    public entry fun review(s:&signer,id:u64,h:vector<u8>,score:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);authorize(m,s,8);
        let r=read(m,id);assert!(r.state==5 && h==r.artifact,PROOF);
        r.decision=score;r.state=6;write(m,id,r)
    }
    public entry fun inspect(s:&signer,id:u64,h:vector<u8>,score:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);authorize(m,s,9);
        let r=read(m,id);assert!(r.state==6 && h==r.artifact && r.score==score,PROOF);
        r.state=if(r.decision==score) 8 else 7;
        write(m,id,r)
    }
    public entry fun restore(s:&signer,id:u64,h:vector<u8>,score:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);authorize(m,s,10);
        let r=read(m,id);assert!(r.state==7 && h==r.artifact && r.score==score,PROOF);
        r.state=8;r.decision=score;write(m,id,r)
    }
    public entry fun consume(s:&signer,id:u64,g:u64,h:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);owner(m,s,id,g);
        let r=read(m,id);assert!(r.state==8 && h==r.artifact && r.score==r.decision,PROOF);
        r.state=9;write(m,id,r)
    }
    /// Atomic subset. No payout address or price can be supplied by the relay.
    public entry fun settle(s:&signer,p:u64,mask:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let who=if(address_of(s)==role(m,11)) 11 else 10;
        authorize(m,s,who);
        assert!(p==m.period && mask>0 && mask < 512,STATE);
        let i=0;
        let count=0;
        while(i < 9){
            if((mask & bit(i))!=0){
                let id=p*9+i;let r=read(m,id);
                assert!(r.state==9,STATE);
                pay(m,r.seller,r.price-105000+r.fee);
                m.fees=m.fees+r.fee;m.paid=m.paid+r.price;
                close(m,&r);r.state=10;write(m,id,r);count=count+1;
            };
            i=i+1;
        };
        pay(m,8,30000*count);pay(m,9,20000*count);pay(m,10,15000*count);pay(m,who,15000*count);
        coin::merge(&mut m.cash,coin::extract(&mut m.escrow,25000*count));m.earned=m.earned+25000*count
    }
    public entry fun advance(s:&signer,p:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let who=manager(m);authorize(m,s,who);
        assert!(m.period==p && p < 8 && m.frozen>0 && m.active==0,STATE);
        assert!(coin::value(&m.escrow)==0 && coin::value(&m.bonds)==0,CASH);
        m.period=p+1;m.frozen=0;m.busy=vector[0,0,0,0];
        let i=0;while(i < 9){*vector::borrow_mut(&mut m.items,i)=blank();i=i+1;};
    }
}
