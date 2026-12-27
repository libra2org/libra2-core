"""Rolling horizon for half-open strip cutting and parallel finishers.
The feasible actions only use demand released through the current business tick.
"""
from itertools import combinations, product
from time import perf_counter_ns

def options(jobs, t, stock, busy, offers, policy="fixed", history=None, limit_ms=35):
    start=perf_counter_ns()
    hist=history or {}
    result=[]
    ready=[j for j in jobs if j[3]<=t<j[4]-1]
    ready.sort(key=lambda j:(j[4],-j[2],j[0]))
    # One cutter, at most three simultaneous obligations per signed lot.
    for size in range(1, min(3,len(ready)) + 1):
        if policy=="solo" and size>1: break
        for group in combinations(ready[:10],size):
            width=sum(j[2] for j in group)
            rights=[(x,i) for i,x in enumerate(stock) if x+width<=10 and (policy!="solo" or not x)]
            if not rights:continue
            x,sheet=max(rights)
            for fs in product(*[[f for f in offers if j[5] & (1<<(f-1))] for j in group]):
                if perf_counter_ns()-start>limit_ms*1e6:
                    return sorted(result,reverse=True)
                parts=[]
                slots=set(busy)
                value=0
                for j,f in zip(group,fs):
                    oid,b,w,r,d,mask,cap,worth=j
                    fee=offers[f]
                    if fee+1>cap:break
                    h=next((h for h in range(t+1,d) if (f,h) not in slots),None)
                    if h is None:break
                    slots.add((f,h))
                    ok,total=hist.get(f,(0,0))
                    prob=(ok+4)/(total+5) if policy=="learning" else 0.8
                    value+=worth*prob-fee-1-(h-r)*0.25-1/(total+1) - (0 if policy=="solo" else 0.2)
                    parts.append(j[:6]+[f,h,fee])
                else:
                    score=value-2.0-0.2*(10-width-x)-0.5*(x==0)
                    if score>0:result.append((round(score,4),[sheet,x,t,parts]))
    return sorted(result,reverse=True)

def survey(worker):
    return [((n+10//w-1)//(10//w))*(1 if worker==1 else 10)-(0 if worker==1 else w*n)
            for w in range(1,11) for n in range(1,11)]

def check_lot(lot, inventory, jobs, offers):
    s,x,t,parts=lot
    assert 0<=s<len(inventory["stock"]) and x==inventory["stock"][s]
    assert 0<t<=60 and not inventory["cutter"]>>t&1
    assert 1<=len(parts)<=3 and x+sum(p[2] for p in parts)<=10
    used={p[0] for p in inventory["products"]+inventory["wip"]}
    taken=set()
    for p in parts:
        k,b,w,r,d,mask,f,h,fee=p
        j=jobs[k]
        assert j[:6]==p[:6] and k not in used and 1<=w<=10
        assert 0<=r<=t<h<d<=63 and f in offers and offers[f]==fee and fee+1<=j[6]
        assert 1<=fee<=5 and mask&(1<<(f-1)) and (f,h) not in taken
        assert not inventory["finish"][f-1]>>h&1
        assert j[7]>fee+1+(h-r)*0.25
        used.add(k)
        taken.add((f,h))
    return sorted({0}|{p[j] for p in parts for j in (1,6)})

