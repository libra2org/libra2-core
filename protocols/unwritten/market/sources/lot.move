// SPDX-License-Identifier: Apache-2.0
/// Genesis XV. Immutable, finite, test chain only. No mint or authority delegation.
module institution::lot {
    use std::signer::address_of;
    use std::vector;
    use libra2_framework::chain_id;
    use libra2_framework::coin::{Self, Coin};
    use libra2_framework::libra2_coin::Libra2Coin;
    use libra2_framework::timestamp::now_seconds;

    const AUTH: u64 = 1;
    const STALE: u64 = 2;
    const CAPITAL: u64 = 3;
    const QUALITY: u64 = 4;
    const TIME: u64 = 5;
    const LIMIT: u64 = 6;
    const LIABILITY: u64 = 7;

    // 0 founder, 1/2 council, 3..6 succession slate, 7..9 customers,
    // 10..12 suppliers, 13..15 reviewers, 16 relay, 17 records custodian.
    struct Supply has store {
        owner: address, remaining: u64, rate: u64, digital: bool, revision: u64
    }
    struct Job has store {
        client: address, request: vector<u8>, pieces: u64, durations: u64, max_price: u64, expiry: u64,
        generation: u64, source: u64, unit: u64, price: u64, fee: u64, reviewer: u64,
        stage: u64, solution: u64, evidence: vector<u8>, opinion: u64, until: u64,
        challenger: u64, correction: u64, used: bool, payment: Coin<Libra2Coin>, costs: Coin<Libra2Coin>
    }
    struct Market has key {
        pin: vector<u8>, charter: vector<u8>, roles: vector<address>,
        generation: u64, manager: address, mode: u64, votes: u64,
        cash: Coin<Libra2Coin>, reserve: u64, revenue: u64, spent: u64,
        uncertain: Coin<Libra2Coin>, standby: Coin<Libra2Coin>, continuity_paid: u64,
        issued: u64, output: u64, loss: u64, damaged: u64, decision: u64, service: vector<u8>,
        stock: vector<Supply>, reviews: vector<u64>, jobs: vector<Job>
    }
    fun role(m: &Market, i: u64): address { *vector::borrow(&m.roles,i) }
    fun active(m: &Market, a: &signer, gen: u64) {
        assert!(m.manager == address_of(a) && m.generation == gen &&
            (m.mode == 1 || m.mode == 5), AUTH)
    }
    fun debit(m: &mut Market, amount: u64): Coin<Libra2Coin> {
        assert!(amount <= 1500000 && coin::value(&m.cash) >= amount + m.reserve, CAPITAL);
        coin::extract(&mut m.cash, amount)
    }
    public entry fun form(a: &signer, pin: vector<u8>, charter: vector<u8>, roles: vector<address>) {
        assert!(address_of(a)==@institution && chain_id::get()==4, AUTH);
        assert!(vector::length(&roles)==18 && vector::length(&pin)==32 && vector::length(&charter)==32, LIMIT);
        let i=0;
        while (i < 18) {
            let who=*vector::borrow(&roles,i);
            let (_, first)=vector::index_of(&roles,&who); assert!(who!=@0x0 && who!=@institution && first==i,AUTH);
            i=i+1;
        };
        let manager=*vector::borrow(&roles,0);
        move_to(a,Market { pin, charter, roles, generation:1,manager,mode:1,votes:0,
            cash:coin::withdraw<Libra2Coin>(a,4000000),reserve:3200000,revenue:0,spent:0,
            uncertain:coin::zero(),standby:coin::zero(),continuity_paid:0,
            issued:0,output:0,loss:0,damaged:0,decision:0,service:vector[],stock:vector[],reviews:vector[],jobs:vector[] });
    }

    public entry fun list(a:&signer, id:u64, quantity:u64, rate:u64, digital:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        assert!(id==vector::length(&m.stock) && id < 3 && role(m,id+10)==address_of(a), AUTH);
        assert!(quantity>0 && quantity<=300 && rate>=50000 && rate<=200000 && digital<=1, LIMIT);
        m.issued=m.issued+quantity;
        vector::push_back(&mut m.stock,Supply{owner:address_of(a),remaining:quantity,rate,digital:digital==1,revision:1})
    }
    public entry fun offer(a:&signer, id:u64, fee:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        assert!(id==vector::length(&m.reviews) && id < 3 && role(m,id+13)==address_of(a), AUTH);
        assert!(fee>=30000 && fee<=100000,LIMIT);
        vector::push_back(&mut m.reviews,fee)
    }
    // Readiness is only payable after a nominated successor has reconstructed the charter.
    public entry fun retain(a:&signer, gen:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        active(m,a,gen);
        assert!(gen==1 && coin::value(&m.standby)==0 && m.continuity_paid==0,STALE);
        let funds=debit(m,50000);
        coin::merge(&mut m.standby,funds)
    }
    public entry fun attest(a:&signer,checkpoint:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        assert!(role(m,17)==address_of(a) && m.generation==2 && m.mode==5,AUTH);
        assert!(vector::is_empty(&m.service) && vector::length(&checkpoint)==32,STALE);
        m.service=checkpoint
    }
    public entry fun record(a:&signer, gen:u64, checkpoint:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        active(m,a,gen);
        assert!(vector::length(&checkpoint)==32 && checkpoint==m.service,AUTH);
        assert!(gen==2 && coin::value(&m.standby)==50000,STALE);
        let custodian=role(m,17);
        coin::deposit(custodian,coin::extract_all(&mut m.standby));
        m.continuity_paid=50000;
        m.spent=m.spent+50000
    }
    // Incident order. The dedicated stock unit is damaged irrevocably.
    // No proof of completion exists. There is deliberately no discretionary release.
    public entry fun quarantine(a:&signer, gen:u64, amount:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        active(m,a,gen);
        assert!(m.revenue>0 && m.damaged==0 && gen==1,STALE);
        let fund=debit(m,amount);
        assert!(amount==240000,LIMIT);
        coin::merge(&mut m.uncertain,fund);
        let s=vector::borrow_mut(&mut m.stock,0);
        assert!(s.remaining>=21,LIMIT);
        s.remaining=s.remaining-21;
        s.revision=s.revision+1;
        m.damaged=21
    }

    // Client funds a single RFP. A later client cannot publish ahead of succession.
    public entry fun demand(a:&signer, id:u64, request:vector<u8>, pieces:u64, durations:u64, budget:u64, expiry:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        assert!(m.mode==1 || m.mode==5,AUTH);
        assert!(id==vector::length(&m.jobs) && id < 3 && role(m,7+id)==address_of(a),AUTH);
        if(id>0) assert!(vector::borrow(&m.jobs,id-1).stage==7,STALE);
        if(id==2) assert!(m.generation>=2 && m.continuity_paid==50000 && durations>=10101 && durations < 1000000,STALE)
        else assert!(durations==0,QUALITY);
        assert!(pieces>0 && pieces<=6 && vector::length(&request)==32 && budget<=4000000,LIMIT);
        assert!(expiry>now_seconds() && expiry<=now_seconds()+600,TIME);
        let payment=coin::withdraw<Libra2Coin>(a,budget);
        vector::push_back(&mut m.jobs,Job{client:address_of(a), request,pieces,durations,max_price:budget,expiry,
            generation:0,source:0,unit:0,price:0,fee:0,reviewer:0,stage:0,solution:0,evidence:vector[],
            opinion:0,until:0,challenger:0,correction:0,used:false,payment,costs:coin::zero()})
    }
    public entry fun accept(a:&signer,gen:u64,id:u64,source:u64,revision:u64,reviewer:u64,price:u64,request:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        active(m,a,gen);
        let s=vector::borrow(&m.stock,source);
        let j=vector::borrow(&m.jobs,id);
        assert!(j.stage==0 && j.request==request && j.expiry>now_seconds() && s.revision==revision,STALE);
        assert!(s.remaining>=j.pieces*21 && (j.durations==0 || s.digital),QUALITY);
        let fee=*vector::borrow(&m.reviews,reviewer);
        let unit=s.rate;
        let amount=unit*j.pieces+fee;
        assert!(price<=j.max_price && price>=amount, CAPITAL);
        let funds=debit(m,amount);
        let j=vector::borrow_mut(&mut m.jobs,id);
        coin::merge(&mut j.costs,funds);
        j.price=price;
        j.source=source;
        j.reviewer=reviewer;
        j.fee=fee;
        j.unit=unit;
        j.generation=gen;
        j.stage=1;
        let s=vector::borrow_mut(&mut m.stock,source);
        s.remaining=s.remaining-j.pieces*21;
        s.revision=s.revision+1
    }
    public entry fun expire(_a:&signer,id:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let j=vector::borrow_mut(&mut m.jobs,id);
        assert!(now_seconds()>=j.expiry && j.stage<=1,TIME);
        if(j.stage==1){
            let s=vector::borrow_mut(&mut m.stock,j.source);
            s.remaining=s.remaining+j.pieces*21;
            s.revision=s.revision+1;
            coin::merge(&mut m.cash,coin::extract_all(&mut j.costs));
        };
        coin::deposit(j.client,coin::extract_all(&mut j.payment));
        j.stage=8
    }
    public entry fun begin(a:&signer,id:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let j=vector::borrow_mut(&mut m.jobs,id);
        assert!(j.stage==1 && vector::borrow(&m.stock,j.source).owner==address_of(a),AUTH);
        assert!(j.expiry>now_seconds(),TIME);
        m.output=m.output+20*j.pieces;
        m.loss=m.loss+j.pieces;
        j.stage=2
    }
    fun feasible(j:&Job):bool {
        if (j.durations==0) return j.solution==j.pieces*20;
        let a=j.durations/10000;
        let b=(j.durations/100)%100;
        let c=j.durations%100;
        let x=j.solution/10000;
        let y=(j.solution/100)%100;
        let z=j.solution%100;
        x<=y && y<=z && z>0 &&
        ((a==x && ((b==y && c==z)||(b==z && c==y))) ||
         (b==x && ((a==y && c==z)||(a==z && c==y))) ||
         (c==x && ((b==y && a==z)||(b==z && a==y))))
    }
    public entry fun deliver(a:&signer,id:u64,solution:u64,evidence:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let j=vector::borrow_mut(&mut m.jobs,id);
        assert!(j.stage==2 && vector::borrow(&m.stock,j.source).owner==address_of(a),AUTH);
        assert!(vector::length(&evidence)==32,QUALITY);
        j.solution=solution;
        j.evidence=evidence;
        j.stage=3
    }
    // The charter permits substitution only for a stranded pre-succession
    // delivery. A successor must reserve the complete published fee increment.
    public entry fun substitute(a:&signer,gen:u64,id:u64,alternate:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        active(m,a,gen);
        let j=vector::borrow(&m.jobs,id);
        assert!(j.generation < gen && j.reviewer==0 && (j.stage==2 || j.stage==3),STALE);
        assert!(alternate>0 && alternate < 3,AUTH);
        let fee=*vector::borrow(&m.reviews,alternate);
        assert!(fee>=j.fee && j.unit*j.pieces+fee<=j.price,CAPITAL);
        let increase=fee-j.fee;
        let funds=debit(m,increase);
        let j=vector::borrow_mut(&mut m.jobs,id);
        coin::merge(&mut j.costs,funds);
        j.reviewer=alternate;
        j.fee=fee
    }
    public entry fun review(a:&signer,id:u64,opinion:u64,evidence:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let j=vector::borrow(&m.jobs,id);
        assert!(role(m,j.reviewer+13)==address_of(a) && j.stage==3 && j.evidence==evidence && opinion<=1, AUTH);
        let j=vector::borrow_mut(&mut m.jobs,id);
        j.opinion=opinion;
        j.until=now_seconds()+12;
        j.stage=4
    }
    public entry fun challenge(a:&signer,id:u64,who:u64,opinion:u64,evidence:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        assert!(who < 3 && role(m,13+who)==address_of(a),AUTH);
        let j=vector::borrow_mut(&mut m.jobs,id);
        assert!(now_seconds()<=j.until,TIME);
        assert!(j.stage==4 && who!=j.reviewer && j.opinion!=opinion && opinion<=1 && j.evidence==evidence,QUALITY);
        j.challenger=who;
        j.correction=opinion;
        j.stage=5
    }
    public entry fun resolve(_a:&signer,id:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let j=vector::borrow_mut(&mut m.jobs,id);
        assert!((j.stage==4 || j.stage==5) && now_seconds()>j.until,TIME);
        let valid=feasible(j);
        let correct=if(valid) 1 else 0;
        if(j.opinion!=correct){
            assert!(j.stage==5 && j.correction==correct,QUALITY);
            j.reviewer=j.challenger;
        };
        if(valid) j.stage=6
        else {
            let reviewer=j.reviewer;
            let fee=j.fee;
            let who=role(m,reviewer+13);
            let j=vector::borrow_mut(&mut m.jobs,id);
            coin::deposit(who,coin::extract(&mut j.costs,fee));
            m.spent=m.spent+fee;
            coin::merge(&mut m.cash,coin::extract_all(&mut j.costs));
            coin::deposit(j.client,coin::extract_all(&mut j.payment));
            j.stage=8;
        }
    }
    public entry fun consume(a:&signer,id:u64,solution:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let j=vector::borrow_mut(&mut m.jobs,id);
        assert!(j.client==address_of(a) && j.stage==6 && feasible(j) && j.solution==solution && !j.used,AUTH);
        j.used=true
    }
    public entry fun settle(_a:&signer,id:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        let j=vector::borrow(&m.jobs,id);
        assert!(j.stage==6 && j.used && feasible(j),STALE);
        let vendor=role(m,j.source+10);
        let reviewer=role(m,j.reviewer+13);
        let j=vector::borrow_mut(&mut m.jobs,id);
        let expense=coin::value(&j.costs);
        coin::deposit(reviewer,coin::extract(&mut j.costs,j.fee));
        coin::deposit(vendor,coin::extract_all(&mut j.costs));
        coin::merge(&mut m.cash,coin::extract(&mut j.payment,j.price));
        coin::deposit(j.client,coin::extract_all(&mut j.payment));
        m.revenue=m.revenue+j.price;
        m.spent=m.spent+expense;
        j.stage=7
    }

    // Both council members must authorize the vacancy. First committed eligible
    // claim for that generation wins. A new generation needs two new votes.
    public entry fun authorize(a:&signer,gen:u64,seat:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        assert!(gen==m.generation && (m.mode==1 || m.mode==5 || m.mode==2),STALE);
        assert!(seat>=1 && seat<=2 && role(m,seat)==address_of(a) && (m.votes & seat)==0, AUTH);
        m.votes=m.votes+seat;
        m.mode=if(m.votes==3) 3 else 2;
    }
    public entry fun claim(a:&signer,gen:u64,who:u64,charter:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        assert!(m.generation==gen && m.mode==3 && m.votes==3 && charter==m.charter,STALE);
        assert!((gen==1 && (who==3 || who==4)) || (gen==2 && who==5) || (gen==3 && who==6),AUTH);
        assert!(address_of(a)==role(m,who),AUTH);
        m.generation=gen+1;
        m.votes=0;
        m.manager=address_of(a);
        m.mode=4
    }
    public entry fun recover(a:&signer,gen:u64,charter:vector<u8>) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        assert!(m.manager==address_of(a) && gen==m.generation && m.mode==4 && m.charter==charter,AUTH);
        m.mode=5
    }
    public entry fun decide(a:&signer,gen:u64,choice:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        active(m,a,gen);
        assert!(choice>=1 && choice<=4 && m.decision==0 && gen==4,STALE);
        m.decision=choice;
        if(choice==3 || choice==4) m.mode=6;
    }
    public entry fun wind(a:&signer,gen:u64) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        assert!(m.mode==6 && m.decision==4 && m.generation==gen && m.manager==address_of(a),AUTH);
        m.mode=7
    }
    public entry fun dissolve(a:&signer) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        assert!(m.mode==7 && role(m,1)==address_of(a),AUTH);
        assert!(coin::value(&m.uncertain)==0 && coin::value(&m.standby)==0,LIABILITY);
        let i=0;
        while(i < vector::length(&m.jobs)){
            let j=vector::borrow(&m.jobs,i);
            assert!(j.stage==7 || j.stage==8,LIABILITY);
            i=i+1;
        };
        m.mode=8
    }
    public entry fun finalize(a:&signer) acquires Market {
        let m=borrow_global_mut<Market>(@institution);
        assert!(m.mode==8 && role(m,2)==address_of(a),AUTH);
        m.mode=9;
        coin::deposit(@institution,coin::extract_all(&mut m.cash))
    }
}
