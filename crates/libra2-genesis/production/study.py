"""Precommitted paired shift experiment. All goods and values are simulated."""
from pathlib import Path
from contract import digest,raw,read,put,SigningKey
from planning import options
from statistics import mean,stdev
from itertools import product
import hashlib,random,resource,time,os,sys,math

CASES=["small","complement","incompatible","abundant","scarce","volatile","failure"]
ARMS=["solo","direct","peer","fixed","learning"]
def seed(label):
    return int.from_bytes(hashlib.sha256(("L2-40:"+label).encode()).digest()[:8],"big")

def workload(case,n):
    rng=random.Random(seed(n))
    stock=30 if case in ["small","abundant"] else (9 if case=="scarce" else 16)
    horizon=30 if stock==30 else (9 if case=="scarce" else 16)
    jobs=[]
    for i in range(30):
        r=(i+1 if case=="small" else i//2+1)
        w=rng.randint(2,9)
        if case=="volatile":r=rng.randint(1,16)
        if case=="small":w=rng.randint(1,3)
        if case=="incompatible":w=rng.randint(6,10)
        if case=="complement":w=(rng.randint(2,8) if i%2==0 else 10-jobs[-1][2])
        mask=1+i%2 if case=="complement" else rng.choice([1,2,3,3])
        jobs.append([i,i%3,w,r,r+rng.choice([2,3,4]),mask,rng.choice([3,4,5]),rng.randint(12,26)])
    # Matched arrivals with a contiguous outage of both services.
    shock=rng.randint(3,10)
    return stock,horizon,jobs,([shock,shock+1,shock+2] if case=="failure" else [])

def inspect_schedule(b,count,lots):
    assert b["stock"]==count and b["lots"]==lots and len(b["jobs"])==30
    from nacl.signing import VerifyKey
    if b["arm"] in ["peer","fixed","learning"]:
        pub=[VerifyKey(bytes.fromhex(v)) for v in b["prices_public"]]
        for row in b["decisions"]:
            if not row["ready"]:continue
            t=row["t"]
            votes=row["signatures"]
            assert len(votes)==(5 if row["attempt"] else 2)
            for f in (1,2):
                pub[f].verify(raw([b["label"],b["case"],t,f,row["prices"][f-1],t+1]),bytes.fromhex(votes[f-1]))
            if row["attempt"]:
                for k,sig in zip(pub,votes[2:]):k.verify(raw(row["attempt"]),bytes.fromhex(sig))
    stock=[0]*count
    cuts=set()
    seen=set()
    finish=set()
    for s,x,t,parts in lots:
        assert 0<=s<count and x==stock[s] and t not in cuts and t not in b["outage"]
        assert 1<=t<=b["horizon"] and 1<=len(parts)<=3
        cuts.add(t)
        assert b["decisions"][t-1]["attempt"]==[s,x,t,parts] and b["decisions"][t-1]["accepted"]
        for p in parts:
            k,i,w,r,d,mask,f,h,fee=p
            j=b["jobs"][k]
            assert p[:6]==j[:6] and k not in seen and 0<=i<3 and 1<=w<=10
            assert r<=t<h<d and 1<=fee<=5 and fee+1<=j[6] and f in (1,2)
            assert (f,h) not in finish and mask in (3,f)
            assert j[7]>fee+1 and fee==b["decisions"][t-1]["prices"][f-1]
            stock[s]+=w
            assert stock[s]<=10
            seen.add(k)
            finish.add((f,h))

def simulate(case,label,arm,skilled=False):
    count,horizon,jobs,down=workload(case,label)
    # The direct peer control signs offers and records an accepted plan locally.
    keys=[SigningKey.generate() for _ in range(3)]
    history={1:[0,0],2:[0,0]}
    retained=[]
    busy=set()
    done=set()
    stock=[0]*count
    logs=[]
    costs=[]
    cpu=time.process_time_ns()
    latency=[]
    for t in range(1,horizon+1):
        begin=time.perf_counter_ns()
        ready=[j for j in jobs if j[3]<=t<j[4]-1 and j[0] not in done]
        prices={1:2,2:2}
        if arm=="learning":
            for f in prices:
                yes,total=history[f]
                prices[f]=max(1,min(4,2+int((f,t+1) in busy)-int(yes*2<total)))
        signatures=[]
        if arm in ["peer","fixed","learning"] and ready:
            for f,price in prices.items():
                msg=raw([label,case,t,f,price,t+1])
                sig=keys[f].sign(msg)
                assert keys[f].verify_key.verify(sig)==msg
                signatures.append(sig.signature.hex())
        # Each contender sees only currently available offers and released jobs.
        feasible=options(ready,t,stock,busy,prices,arm,history)
        if arm=="learning" and skilled:
            feasible=sorted(feasible,key=lambda v:(len(v[1][3]),v[0]),reverse=True)
        if arm=="direct":
            # Exact immediate search over the bounded action set with a second,
            # congestion-aware ranking to prioritize expiring requests.
            feasible.sort(key=lambda v:(sum(p[4]==t+2 for p in v[1][3])*4+v[0]),reverse=True)
        lot=feasible[0][1] if feasible else None
        if lot and signatures:
            for k in keys:
                vote=k.sign(raw(lot))
                assert k.verify_key.verify(vote)==raw(lot)
                signatures.append(vote.signature.hex())
        elapsed=(time.perf_counter_ns()-begin)/1e6
        late=elapsed>40
        failed=bool(lot and t in down)
        accepted=bool(lot and not late and not failed)
        if lot:
            for p in lot[3]:
                a=history[p[6]]
                a[0]+=int(accepted)
                a[1]+=1
            if accepted:
                retained.append(lot)
                for p in lot[3]:
                    done.add(p[0])
                    stock[lot[0]]+=p[2]
                    busy.add((p[6],p[7]))
        latency.append(elapsed)
        cost=0.015*len(signatures)+.03*len(ready)+.12*failed+.002*len(feasible)
        costs.append(cost)
        logs.append(dict(t=t,ready=[j[0] for j in ready],prices=list(prices.values()),attempt=lot,
            top=[x[0] for x in feasible[:3]],candidates=len(feasible),late=late,
            failed=failed,accepted=accepted,elapsed=elapsed,signatures=signatures))
    parts=[p for lot in retained for p in lot[3]]
    sheets=sum(bool(w) for w in stock)
    value=sum(jobs[p[0]][7] for p in parts)
    waste=10*sheets-sum(stock)
    delay=sum(p[7]+1-p[3] for p in parts)
    cpu_ms=(time.process_time_ns()-cpu)/1e6
    realized=[0.0]*3
    for p in parts:
        realized[p[1]]+=jobs[p[0]][7]-1-p[8]-.25*(p[7]+1-p[3])
        realized[p[6]]+=p[8]
        realized[0]+=1
    # Charge consumed area and discarded remainder separately.
    training=1.5 if arm=="learning" else 0
    total=0.45*sum(stock)+0.6*waste+2*len(retained)+sum(costs)+.02*cpu_ms+training+.05*(horizon-len(retained))+.25*delay+4*(30-len(parts))
    realized[0]-=total-.25*delay
    score=(value-total)/30
    b=dict(label=label,case=case,arm=arm,stock=count,horizon=horizon,jobs=jobs,outage=down,
        lots=retained,decisions=logs,prices_public=[bytes(k.verify_key).hex() for k in keys],
        specialist=skilled,value=value,units=len(parts),sheets=sheets,waste_area=waste*10,
        material_area=sum(stock)*10,delay=delay,cost=total,net=realized,score=score,
        retries=sum(row["failed"] for row in logs),cpu_ms=cpu_ms,latency_ms=latency,
        peak_rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        utilization=len(retained)/horizon,stockouts=sum(not any(x+j[2]<=10 for x in stock) for j in jobs if j[0] not in done),
        concentration=sum((sum(p[6]==f for p in parts)/max(1,len(parts)))**2 for f in (1,2)))
    shadow=time.perf_counter_ns()
    inspect_schedule(b,count,retained)
    b["shadow_ms"]=(time.perf_counter_ns()-shadow)/1e6
    b["check_cpu_ms"]=(time.process_time_ns()-cpu)/1e6-cpu_ms
    check=.02*b["check_cpu_ms"]
    b["cost"]+=check
    b["net"][0]-=check
    b["score"]-=check/30
    return b

def files():
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),Path(__file__).with_name("planning.py")]}

def freeze(root):
    root.mkdir(exist_ok=True)
    assert not (root/"protocol.json").exists()
    # Pilot variance and validation are evaluated before any final seeds.
    pilot=[]
    for i in range(5):
        for case in CASES:
            rows=[simulate(case,"pilot"+str(i),arm) for arm in ARMS]
            pilot.append([x["score"] for x in rows])
    train={}
    for case in CASES:
        train[case]=[]
        for phase in ["train","validation"]:
            deltas=[]
            for i in range(6):
                a,b=[simulate(case,phase+str(i),"learning",flag) for flag in [False,True]]
                deltas.append((b["units"]-a["units"])*15 - (b["waste_area"]-a["waste_area"])*.06)
            train[case].append(mean(deltas))
    # Exploratory design with a fixed minimum of ten and conservative precision.
    sd=max(stdev(v[4]-v[1] for v in pilot[i::len(CASES)]) for i in range(len(CASES)))
    n=max(10,math.ceil((4*sd/4)**2))
    protocol=dict(version=1,files=files(),pilot=pilot,validation=train,n=n,
        topology="three owners, one cutter, two finishers, 7 equal validators per native deployment",
        primary="system value / 30 released demands",parity="no completion deficit, no safety errors",
        method="paired seeds, two-sided Bonferroni Student intervals for 7 x 8 comparisons, separately compare every direct control",
        threshold=.25,precision="pilot normal planning half-width 4 units, fixed N, no interim looks",
        budget="40 ms / tick, one planner, 10 ready jobs, 3 components per cut, no model, identical offer access",
        costs="0.45 used strip, 0.60 scrap strip, 2 setup, .25 delay, 4 unmet, .05 idle, .015 signature, .03 quote, .12 failed, .002 candidate, .02 CPU ms, 1.5 adaptive training, .001 native ms plus .0001 gas",
        value="12 to 26, integer uniform",scenarios=CASES,arms=ARMS,
        commitments=[hashlib.sha256(str(seed("test"+str(i))).encode()).hexdigest() for i in range(n)])
    put(root/"protocol.json",protocol)
    print("protocol",digest("protocol",protocol),"n",n,flush=True)

def prepare(root):
    protocol=read(root/"protocol.json")
    assert files()==protocol["files"]
    for c in CASES:
        for j in range(protocol["n"]):
            for arm in ARMS:
                path=root/f"{c}-{j}-{arm}.json"
                if path.exists():continue
                b=simulate(c,"test"+str(j),arm,arm=="learning" and min(protocol["validation"][c])>0)
                put(path,b)
    print("completed direct controls and native proposals",flush=True)

def settle(cell):
    root=Path(os.environ["R"])/"study"
    protocol=read(root/"protocol.json")
    assert files()==protocol["files"]
    n=0
    for c in CASES:
        for j in range(protocol["n"]):
            for arm in ("fixed","learning"):
                key=f"{c}-{j}-{arm}"
                if (root/(key+".receipt")).exists():continue
                bundle=read(root/(key+".json"))
                n+=1
                put(cell.out/f"shift-{n}.json",bundle)
                start=time.perf_counter_ns()
                for d in reversed(cell.roles):put(d/f"shift-{n}",bundle)
                cell.reached(n+3)
                elapsed=(time.perf_counter_ns()-start)/1e6
                put(cell.out/f"time-{n}.json",dict(key=key,ms=elapsed))
                if n%10==0:print("shift",n,key,round(elapsed),flush=True)

def collect(out):
    from replay import verify
    verify(out)
    for e in read(out/"proof.json")[0]["events"][3:]:
        n=e["revision"]-3
        row=read(out/f"time-{n}.json")
        b=read(out/f"shift-{n}.json")
        root=out.parent/"study"
        assert b==read(root/(row["key"]+".json"))
        put(root/(row["key"]+".receipt"),dict(run=out.name,index=n,ms=row["ms"],gas=e["gas"],hash=e["hash"]))

if __name__=="__main__":
    if not __debug__:raise SystemExit("checks required")
    root=Path(os.environ["R"])/"study"
    if sys.argv[1]=="freeze":freeze(root)
    elif sys.argv[1]=="prepare":prepare(root)
    else:collect(Path(sys.argv[1]))

