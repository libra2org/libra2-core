"""Compare native settlement with the service computation held fixed."""
import math
import resource
import statistics as stats
import traceback
from chain import Chain, BIN, L, R, V, MODES, sandbox, load, put, os, sys, time, json, sp
from services import demand, compute, verify, SERVICES, digest


def wallet(c, action, *args, data=None, at=None, wait=0):
    d = at or c.d/"owner0"
    deadline = time.monotonic()+wait
    while True:
        p = sp.run(sandbox(L / ("offline.sb" if action=="offline" else "loopback.sb"),
                BIN/"agent-wallet",action,d,*args),capture_output=True,timeout=25,
                input=json.dumps(data).encode() if data is not None else b"")
        if p.returncode==0:
            return json.loads(p.stdout.splitlines()[-1])
        if time.monotonic() >= deadline:
            raise ValueError(action+" "+p.stderr.decode()[-500:])
        time.sleep(.18)


def included(c, tx):
    try:
        return "version" in c.read(0,"/transactions/by_hash/"+tx)
    except OSError:
        return False


def seconds():
    return time.monotonic_ns()/1e9


def q(values, p):
    return sorted(values)[math.ceil(p*len(values))-1]


def trial(block, mode):
    c = Chain(mode)
    rows = []
    info = dict(block=block,mode=mode,folder=c.name,failed=True,load=os.getloadavg())
    try:
        c.setup()
        wallet(c,"init")
        c.until(lambda:c.epoch()>=2)
        # End one training epoch before scoring. Same seat outage position
        # in each matched trial, independent of the learned schedule.
        missing = 6-(block % 6)
        c.kill("v"+str(missing))
        def crossed():
            time.sleep(.35)
            return c.epoch()>=3
        c.until(crossed,130)
        started = seconds()
        for j in range(12):
            if j==4:
                c.nodes([missing])
            n=1000+block*12+j
            job=demand(n)
            service=SERVICES[j%3]
            artifact=compute(service,job)
            assert verify(service,job,artifact)
            request=dict(id=digest([c.pin,n]),amount=900000,provider=1+j%2,service=service,
                         artifact=digest([service,job,artifact]),value=30000000,ttl=180)
            lock=seconds()
            record=wallet(c,"sign",data=request,wait=12)
            t=seconds()
            sent=wallet(c,"submit",record["id"])
            assert sent["tx_hash"]==record["tx_hash"]
            c.until(lambda:included(c,sent["tx_hash"]),40)
            elapsed=seconds()-t
            proof=wallet(c,"reconcile",record["id"],wait=25)
            assert proof["status"]=="FINALIZED" and proof["artifact"]==request["artifact"]
            rows.append(dict(proof, inclusion=elapsed, proof_time=seconds()-t, lock=seconds()-lock))
            put(c.out/"receipts.json",rows)
        total=seconds()-started
        c.until(lambda:c.ready() and min(c.versions())>=rows[-1]["version"])
        c.pins(c.d/"reader")
        for row in rows:
            check=wallet(c,"verify",c.pin,c.waypoint,row["tx_hash"],row["id"],at=c.d/"reader",wait=8)
            assert check["version"]==row["version"] and check["count"]==row["count"]
        put(c.out/"wallet.json",wallet(c,"status"))
        info.update(seconds=total, tps=len(rows)/total, gas=sum(r["gas"] for r in rows),
                    lock=stats.mean(r["lock"] for r in rows),
                    inclusion=stats.median(r["inclusion"] for r in rows),
                    **{f"p{p}":q([r["proof_time"] for r in rows],p/100) for p in (50,95,99)})
        info["failed"]=False
    except Exception as e:
        info["error"]=str(e)[:450]
        traceback.print_exc()
    finally:
        c.close()
        trace=c.consensus_trace()
        counts={}
        timeouts=0
        for row in trace["rounds"]:
            key,failed=next(iter(row["replicas"].values()))
            counts[key]=counts.get(key,0)+1
            timeouts+=failed
        usage=resource.getrusage(resource.RUSAGE_CHILDREN)
        info.update(completed=len(rows), common=trace["common"], conflicts=trace["conflicts"],
                    timeouts=timeouts, cpu=usage.ru_utime+usage.ru_stime,
                    shortened=sum(t[2]>t[3] for t in trace["pulls"]),
                    hhi=sum((v/max(1,len(trace["rounds"])))**2 for v in counts.values()))
        info["failed"] |= bool(trace["conflicts"] or not trace["common"])
        put(c.out/"trial.json",info)
        print(json.dumps(info), flush=True)
    return info


def campaign(root, slots):
    from concurrent.futures import ThreadPoolExecutor
    root.mkdir(exist_ok=True)
    assert slots in (1,2)
    def run(pair):
        b,m=pair
        path=root/f"{b}-{m}.json"
        if path.exists():
            return
        with path.with_suffix(".log").open("xb") as log:
            p=sp.run([sys.executable,"-B",__file__,"trial",str(b),m],stdout=log,stderr=sp.STDOUT)
        name=path.with_suffix(".log").read_text().splitlines()[0]
        assert name.startswith("z-x-"+m+"-") and name.rsplit("-",1)[-1].isdigit()
        src=R/name/"trial.json"
        put(path,load(src) if src.exists() else dict(failed=True,block=b,mode=m,folder=name,exit=p.returncode))
        print(b,m,load(path)["failed"],flush=True)
    with ThreadPoolExecutor(slots) as pool:
        for b in range(3):
            list(pool.map(run,[(b,m) for m in MODES[b:]+MODES[:b]]))
            if any((V/"active").glob("*.stop")) or (root/"stop").exists():
                break


if __name__=="__main__":
    if sys.argv[1:2]==["trial"]:
        trial(int(sys.argv[2]),sys.argv[3])
    else:
        campaign(R/"native-study",int(os.getenv("STUDY_SLOTS","1")))
