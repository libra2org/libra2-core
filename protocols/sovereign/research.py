# Copyright (c) 2026 Libra2 Contributors
# SPDX-License-Identifier: Apache-2.0
"""Paired synthetic histories. No network, private data, validator or native measurements."""
import argparse
from bisect import bisect_right
from collections import Counter
import gzip
import hashlib
from itertools import accumulate
import json
import math
from pathlib import Path
from random import Random
from statistics import fmean, stdev

from services import SERVICES, compute, consume, demand, verify

SEED, N, DEMANDS = 100043, 10000, 12
POLICIES = "native reputation rotation fixed adaptive explore inverted".split()
DIRECT = ["local", "central", "replicated"]
ARMS = DIRECT + ["ix", "alink", "fixed", "adaptive", "explore"]
CASES = ("healthy", "unequal", "intermittent", "disappearance", "correlated", "congestion",
         "changing", "delay", "partition", "restart", "epoch", "model_outage")
SLOTS = 3 * DEMANDS
SEATS = range(7)
TIMEOUT = 900
ROOT = Path(__file__).resolve().parent


def rng(cohort, index, channel):
    label = f"{SEED}:{cohort}:{index}:{channel}".encode("ascii")
    return Random(int.from_bytes(hashlib.sha256(label).digest(), "big"))


def scenario(cohort, index):
    name = CASES[index % len(CASES)]
    conditions, training, slots = [rng(cohort, index, k) for k in ("conditions", "training", "slots")]
    # Permuting physical seats keeps scripted disruptions independent of index ties.
    order = conditions.sample(SEATS, 7)
    reliability = [conditions.uniform(.97, 1.) for _ in SEATS]
    if name in ("unequal", "changing", "disappearance", "restart"):
        for s, p in zip(order, (.28, .60, .78)):
            reliability[s] = p
    slow = [conditions.randrange(20, 81) for _ in SEATS]
    prior = [[0, 0] for _ in SEATS]
    polls = [[] for _ in SEATS]
    for t in range(56):
        s = t % 7
        prior[s][int(training.random() >= reliability[s])] += 1
        polls[s].append(training.random() < .78)
    draws = []
    for t in range(SLOTS):
        if name == "changing" and t == 9:
            reliability.reverse()
        up = [slots.random() < reliability[s] for s in SEATS]
        outage = []
        if name == "intermittent" and t % 5 < 2:
            outage = order[:2]
        if name == "disappearance":
            outage = order[:1]
        if name == "correlated" and 9 <= t < 16:
            outage = order[:3]
        if name == "restart" and 5 <= t < 21:
            outage = order[:2]
        if name == "epoch" and t >= 18:
            outage = order[-1:]
        for s in outage:
            up[s] = False
        delay = [slow[s] + slots.randrange(10, 61) for s in SEATS]
        if name == "congestion" and 6 <= t < 30:
            delay = [d + slots.randrange(70, 400) for d in delay]
        execution = slots.randrange(40, 91)
        if name == "delay" and t % 4 == 0:
            execution += 750
        groups = [0] * 7
        if name == "partition" and 8 <= t < 20:
            for s in order[:(3 if t < 16 else 2)]:
                groups[s] = 1
        missing = set(order[:4]) if name == "model_outage" and t >= 6 else set()
        draws.append((up, groups, delay, execution, slots.random(), slots.random() < .8, missing))
    return name, prior, polls, draws


def ranking(counts, mode, epoch):
    def key(i):
        ok, miss = counts[i]
        score = ((ok + 1) << 16) // (ok + miss + 2)
        return (0 if mode == "fixed" else score if mode == "inverted" else -score, (i - epoch) % 7)
    return sorted(SEATS, key=key)


def choose(mode, ordered, t, lottery, prior):
    if mode == "rotation":
        return t % 7
    if mode in ("native", "reputation"):
        cumulative = list(accumulate(1 if miss*10 > ok+miss else 1000 if ok else 10 for ok,miss in prior))
        return bisect_right(cumulative, lottery * cumulative[-1])
    if mode == "fixed":
        return ordered[t % 7]
    pos = t % 9
    if pos == 7:
        pos = 0
    elif pos == 8:
        pos = 2 + (t//9) % 5 if mode == "explore" else 1
    return ordered[pos]


def quantile(samples, p):
    return sorted(samples)[math.ceil(p * len(samples))-1] if samples else None


def consensus(mode, world):
    _, prior, history, draws = world
    rank = ranking(prior, mode, 3)
    polls = [row[:] for row in history]
    shortened = [0]*7
    seat_counts = Counter()
    sample = [[0,0] for _ in SEATS]
    deadlines, by_service = [], [0]*3
    gaps = [0]*7
    max_gap = failures = elapsed = messages = cpu = recovery = pending = 0
    origin = 0
    for t,(up, group, delay, execution, lottery, empty, missing) in enumerate(draws):
        if t % 3 == 0:
            since, result = 0, None
        s = choose(mode, rank, t-origin, lottery, prior)
        seat_counts[s] += 1
        for i in SEATS:
            gaps[i] = 0 if i == s else gaps[i]+1
        max_gap = max(max_gap, max(gaps))
        peers = [i for i in SEATS if up[i] and group[i] == group[s]]
        ready = up[s] and len(peers) >= 5
        # Only non-inclusion opportunities are treated as idle.
        idle = result is not None
        adaptive_poll = mode in ("adaptive", "explore", "inverted", "reputation") and s not in missing
        short = idle and adaptive_poll and sum(polls[s])>=7 and shortened[s]<3
        poll_ms = (225 if short else 300) if idle else 0
        if idle and up[s]:
            shortened[s] = shortened[s]+1 if short else 0
            if not short:
                polls[s] = polls[s][1:] + [empty]
        ms = (delay[s] + sorted(delay[i] for i in peers)[4] + execution + poll_ms) if ready else TIMEOUT
        ok = ms < TIMEOUT
        duration = ms if ok else TIMEOUT
        messages += (2*(len(peers)-1) if up[s] else 0) + (len(peers)-1 if ok else sum(up))
        cpu += 7 + len(peers) + int(adaptive_poll) + (2*len(peers) if ok else 0)
        failures += int(not ok)
        elapsed += duration
        since += duration
        sample[s][int(not ok)] += 1
        if not ok or pending:
            pending += duration
            recovery = max(recovery,pending)
            if ok:
                pending = 0
        if ok and result is None:
            result = since
            by_service[(t//3)%3] += 1
        if t % 3 == 2:
            deadlines.append(result)
        if origin == 0 and t >= 17 and ok:
            # Only a simulated committed boundary exposes the prior sample.
            origin, prior = t+1, sample
            rank = ranking(prior, mode, 4)
            gaps = [0]*7
    times = [v for v in deadlines if v is not None]
    if mode in ("fixed","adaptive","explore","inverted") and max_gap >= (7 if mode=="fixed" else 9):
        raise ValueError("schedule bound")
    return dict(tps=1000*len(times)/elapsed,
                p50=quantile(times,.5), p95=quantile(times,.95), p99=quantile(times,.99),
                failed_rounds=failures, recovery_ms=recovery, censored=int(pending>0),
                messages=messages, cpu_units=cpu, max_gap=max_gap,
                hhi=sum((k/SLOTS)**2 for k in seat_counts.values()),
                inclusion_gap=(max(by_service)-min(by_service))/(DEMANDS/3),
                cost=(messages*.001+cpu*.002)/len(times) if times else None,
                completed=len(times)/DEMANDS), deadlines


def workloads(cohort, index, world):
    source = rng(cohort,index,"jobs")
    for n in range(DEMANDS):
        service = SERVICES[n%3]
        job = demand(source.getrandbits(48))
        result = compute(service,job)
        if not verify(service,job,result) or not consume(service,job,result) or verify(service,job,{}):
            raise ValueError("service oracle")
        benefit = source.uniform(8,16)
        local = source.uniform(1,8)
        audit = source.uniform(.10,.35)
        providers = []
        for provider in ("B","C"):
            resource = source.uniform(.8,3.2)
            quote = resource + source.uniform(.15,1.2)
            providers.append((quote,provider,resource,source.random()<.035))
        quote, provider, resource, bad = min(providers)
        up, group, *_ = world[3][3*n]
        direct = up[0] and group[0]==0
        replicated = sum(up[i] and group[i]==0 for i in range(3))>=2
        yield benefit, local, audit, quote, provider, resource, bad, direct, replicated


def economy(arm, jobs, schedules):
    totals = Counter()
    coord, processing = {"central":(.10,.05),"replicated":(.22,.13),"ix":(.30,.38),
                         "local":(0.,0.)}.get(arm,(.16,.38))
    for n,(benefit,local,audit,quote,provider,resource,bad,direct,replicated) in enumerate(jobs):
        outsourced = arm!="local" and quote + coord + processing + .1 < local
        verification = audit
        compute_cost = local
        overhead = expense = recovery = lock = paid = 0
        done = True
        if outsourced:
            overhead = coord
            if bad:
                # The customer pays for fallback work after the failed audit.
                compute_cost += resource
                verification += audit
                recovery = .6
            else:
                compute_cost, expense = resource, processing
                if arm == "central":
                    latency = 70 if direct else None
                elif arm == "replicated":
                    latency = 140 if replicated else None
                else:
                    mode = "native" if arm in ("ix","alink") else arm
                    latency = schedules[mode][n] if arm != "ix" or direct else None
                done = latency is not None
                lock = (latency if done else 3*TIMEOUT)/1000
                paid = quote if done else 0
                recovery = 0 if done else .9
        earned = benefit if done else 0
        delay, reservation = .15*lock, .02*quote*lock
        cost = compute_cost + verification + overhead + expense + delay + reservation + recovery
        # Internal payments cancel, including verifier and operator compensation.
        external = resource if outsourced else 0
        vf = audit * 1.15 if paid else 0
        admin = 1.1*(overhead+expense) if paid else 0
        checker = vf - verification
        operator = admin - overhead - expense
        vendor = paid - external
        buyer = earned - paid - admin - vf - (compute_cost-external) - delay - reservation - recovery
        net = earned-cost
        if not math.isclose(net, buyer+vendor+checker+operator, abs_tol=1e-9):
            raise ValueError("unbalanced resource model")
        totals.update(dict(net=net, completed=int(done), cost=cost, provider=vendor,
                           provider_b=vendor if provider=="B" else 0, provider_c=vendor if provider=="C" else 0,
                           operator=operator, buyer=buyer, verifier=checker, outsourced=int(outsourced),
                           value=earned, payment=paid, verification=verification, computation=compute_cost,
                           coordination=overhead, settlement=expense, lock_seconds=lock, opportunity=delay,
                           reservation=reservation, recovery=recovery, unresolved=int(not done),
                           exposure=quote if not done else 0))
    return {k:v/DEMANDS for k,v in totals.items()}


def history(cohort, index):
    world = scenario(cohort,index)
    rows, schedules = {}, {}
    for mode in POLICIES:
        rows[mode], schedules[mode] = consensus(mode,world)
    jobs = list(workloads(cohort,index,world))
    return {"index":index, "case":world[0], "consensus":rows,
            "economy":{a:economy(a,jobs,schedules) for a in ARMS}}


def interval(values):
    avg = fmean(values)
    width = 1.96*stdev(values)/math.sqrt(len(values))
    return [avg-width,avg+width]


def compare(rows, field, arm, reference, metric):
    delta = [r[field][arm][metric] - r[field][reference][metric] for r in rows
             if r[field][arm][metric] is not None and r[field][reference][metric] is not None]
    return dict(n=len(delta), delta=fmean(delta), ci=interval(delta)) if len(delta)>1 else dict(n=len(delta))


def report(rows):
    summary = {"histories":len(rows)}
    for field, arms, primary in (("economy",ARMS,"net"),("consensus",POLICIES,"tps")):
        means = {}
        for arm in arms:
            observations = [r[field][arm] for r in rows]
            means[arm] = {}
            for key in observations[0]:
                values = [item[key] for item in observations if item[key] is not None]
                means[arm][key] = fmean(values) if values else None
                if key == primary:
                    means[arm]["ci"] = interval(values)
                if len(values)<len(rows):
                    means[arm][key+"_missing"] = len(rows)-len(values)
            if field=="consensus":
                means[arm]["worst_gap"] = max(v["max_gap"] for v in observations)
        summary[field] = means
    best = max(DIRECT,key=lambda k:summary["economy"][k]["net"])
    summary["best_direct"] = best
    summary["paired_economy"] = {}
    for arm in ARMS:
        p = {ref:compare(rows,"economy",arm,ref,"net") for ref in DIRECT}
        p["beats_direct"] = all(p[ref]["ci"][0]>0 for ref in DIRECT)
        summary["paired_economy"][arm] = p
    summary["paired_consensus"] = {m:{k:compare(rows,"consensus",m,"native",k)
                                       for k in ("tps","p95","failed_rounds","inclusion_gap","cost")}
                                   for m in POLICIES}
    return summary


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(output):
    archive = output.with_suffix(".histories.jsonl.gz")
    if output.exists() or archive.exists():
        raise FileExistsError("preserve previous evidence, select a fresh destination")
    output.parent.mkdir(parents=True, exist_ok=True)
    sources = {f:digest(ROOT/f) for f in ("research.py","registry.md","RESEARCH.md","services.py")}
    rows = []
    with archive.open("xb") as stream, gzip.GzipFile(filename="", mode="wb", fileobj=stream,
                                                    compresslevel=2,mtime=0) as zipped:
        for i in range(N):
            row = history("evaluation",i)
            rows.append(row)
            zipped.write((json.dumps(row,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode())
            if (i+1)%1000 == 0:
                print(i+1, "paired histories",flush=True)
    result = dict(kind="simulation",seed=SEED,cohort="evaluation",demands=DEMANDS,sources=sources,
                  archive=archive.name,sha256=digest(archive),**report(rows))
    result["scenarios"] = {case:report([r for r in rows if r["case"]==case]) for case in CASES}
    if any(digest(ROOT/k)!=v for k,v in sources.items()):
        raise ValueError("source changed during scoring")
    with output.open("x") as stream:
        json.dump(result,stream,sort_keys=True,indent=2,allow_nan=False)
    for arm in ARMS:
        print(arm,result["economy"][arm]["net"],result["paired_economy"][arm][result["best_direct"]])


def test():
    for mask in range(128):
        samples = [(64,0) if mask & (1<<i) else (0,64) for i in SEATS]
        for mode in POLICIES[3:]:
            rank = ranking(samples,mode,3)
            for block in range(5):
                period = 7 if mode=="fixed" else 9
                picks = [choose(mode,rank,t,0,samples) for t in range(period*block,period*(block+1))]
                assert set(picks)==set(SEATS) and max(Counter(picks).values())<=2
    rows = [history("validation",i) for i in range(2*len(CASES))]
    assert rows[0] == history("validation",0)
    assert all(row["economy"]["local"]["completed"]==1 for row in rows)
    assert all(row["consensus"]["adaptive"]["failed_rounds"]>=8 for row in rows if row["case"]=="partition")
    assert all(row["economy"][a]["unresolved"]==1-row["economy"][a]["completed"]
               or math.isclose(row["economy"][a]["unresolved"],1-row["economy"][a]["completed"])
               for row in rows for a in ARMS)
    assert report(rows)["paired_consensus"]["native"]["tps"]["ci"]==[0,0]
    print("128 seat masks, 4 ABFT schedules, 5 cycles and 24 disjoint validation histories passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", action="store_true")
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if not __debug__:
        parser.error("optimized interpreter is unsupported")
    if args.test:
        test()
    elif args.output:
        run(args.output)
    else:
        parser.error("use --test or a fresh JSON output path")
