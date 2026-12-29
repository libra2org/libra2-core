# Copyright (c) 2026 Libra2 Contributors
# SPDX-License-Identifier: Apache-2.0
"""Post-hoc sensitivity analysis for the paired economic model.

The original model tests direct availability at the first opportunity. The
settlement arms may use three. Here direct controls can retry on slots 2 and
3 under the same seat masks. A missed slot costs the 900ms timeout plus
opportunity and reserve cost. Two fee models either reuse the original setup
or pay its full resource charge on every extra attempt. The original output,
provider policy and all settlement arms remain frozen.
"""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import fmean

from research import (ARMS, DEMANDS, N, ROOT, SEED, TIMEOUT, digest, economy,
                      interval, scenario, workloads)


def retry_total(arm, jobs, world):
    base_latency = 70 if arm=="central" else 140
    setup = .15 if arm=="central" else .35
    adjusted, holding, repeated = [], 0., 0.
    for n, job in enumerate(jobs):
        _, local, _, quote, _, _, bad, direct, replicated = job
        opportunities = []
        for up, group, *_ in world[3][3*n:3*n+3]:
            ready = [up[i] and group[i]==0 for i in range(3)]
            opportunities.append(ready[0] if arm=="central" else sum(ready)>=2)
        if opportunities[0] != (direct if arm=="central" else replicated):
            raise ValueError("response mask mismatch")
        adjusted.append((*job[:-2],any(opportunities),any(opportunities)))
        if not bad and quote + setup + .1 < local:
            extra = opportunities.index(True) if any(opportunities) else 2
            repeated += setup * extra
            if any(opportunities):
                assert base_latency+TIMEOUT*extra<=3*TIMEOUT
                holding += (.15+.02*quote)*extra*TIMEOUT/1000
            # If all attempts fail, the original unresolved window is retained.
    one_setup = economy(arm, adjusted, {})["net"]-holding/DEMANDS
    return one_setup, one_setup-repeated/DEMANDS


def summarize(rows):
    best = max(("local","central","replicated"),key=lambda k:fmean(rows[k]))
    result = {"best_direct":best, "means":{k:fmean(v) for k,v in rows.items()}}
    for arm in ARMS[3:]:
        deltas = [a-b for a,b in zip(rows[arm],rows[best])]
        result[arm] = {"delta":fmean(deltas), "ci":interval(deltas)}
    return result


def run(path):
    baseline = json.loads(path.read_bytes())
    source = path.with_suffix(".histories.jsonl.gz")
    if (baseline["kind"]!="simulation" or baseline["seed"]!=SEED or baseline["cohort"]!="evaluation"
            or digest(source)!=baseline["sha256"] or digest(ROOT/"research.py")!=baseline["sources"]["research.py"]
            or digest(ROOT/"services.py")!=baseline["sources"]["services.py"]):
        raise ValueError("unrecognized baseline")
    arms = [defaultdict(list),defaultdict(list)]
    strata = [defaultdict(lambda:defaultdict(list)) for _ in arms]
    with gzip.open(source) as stream:
        for i, raw in enumerate(stream):
            row = json.loads(raw)
            world = scenario("evaluation",i)
            if row["index"]!=i or world[0]!=row["case"]:
                raise ValueError("unmatched history")
            jobs = list(workloads("evaluation",i,world))
            for arm in ARMS:
                base = row["economy"][arm]["net"]
                if arm in ("central","replicated"):
                    if base != economy(arm,jobs,{})["net"]:
                        raise ValueError("baseline replay")
                    net = retry_total(arm,jobs,world)
                else:
                    net = base,base
                for k,value in enumerate(net):
                    arms[k][arm].append(value)
                    strata[k][row["case"]][arm].append(value)
    if len(arms[0]["local"])!=N:
        raise ValueError("incomplete archive")
    result = {"kind":"simulation", "post_hoc":True, "baseline":digest(path), "histories":N, "seed":SEED}
    for k,name in enumerate(("reuse_setup","repeat_setup")):
        result[name] = summarize(arms[k])
        result[name]["scenarios"] = {case:summarize(s) for case,s in strata[k].items()}
    with path.with_suffix(".sensitivity.json").open("x") as stream:
        json.dump(result,stream,indent=2,sort_keys=True,allow_nan=False)
    for name in ("reuse_setup","repeat_setup"):
        print(name,result[name]["means"],"ALink minus best direct",result[name]["alink"])


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("baseline", type=Path)
    run(ap.parse_args().baseline)
