"""Small deterministic production jobs and independent acceptance predicates."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
import random

SERVICES = ("layout", "data", "audit")


def digest(item):
    return sha256(json.dumps(item, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def demand(n):
    rnd = random.Random(100043+n)
    a, b = rnd.randint(50,85), rnd.randint(51,92)
    return {"index": n, "strips": [a,b,100-a,100-b],
            "samples": [rnd.randrange(10) for _ in range(96)],
            "claims": [[a,b,a+b], [a,b,a+b+n%3]]}


def compute(service, job):
    if service == "layout":
        # Minimize 100-unit stock pieces for four full-height strips.
        widths = job["strips"]
        for i in range(1,len(widths)):
            for part in combinations(range(len(widths)),i):
                if sum(widths[j] for j in part)==100:
                    return {"cut":[list(part),sorted(set(range(4))-set(part))]}
        raise ValueError("infeasible")
    if service == "data":
        counts = Counter(job["samples"])
        return {"histogram":[counts[k] for k in range(10)]}
    if service == "audit":
        return {"invalid":[i for i,(a,b,c) in enumerate(job["claims"]) if a+b!=c]}
    raise ValueError("unsupported")


def verify(service, job, artifact):
    # Use distinct algorithms and strict integer encodings. Untrusted output
    # can never add fields or alter the caller's job.
    if service=="layout":
        cuts = artifact.get("cut")
        return (set(artifact)=={"cut"} and type(cuts) is list and len(cuts)==2
                and all(type(row) is list and 0<len(row)<=4 for row in cuts)
                and all(type(j) is int for row in cuts for j in row)
                and sorted(cuts[0]+cuts[1])==list(range(4))
                and all(sum(job["strips"][j] for j in row)<=100 for row in cuts))
    if service=="data":
        return digest(artifact)==digest({"histogram":[job["samples"].count(i) for i in range(10)]})
    if service=="audit":
        return digest(artifact)==digest({"invalid":[i for i,(x,y,z) in enumerate(job["claims"]) if z-y!=x]})
    return False


def consume(service, job, artifact):
    if not verify(service,job,artifact):
        raise ValueError("unverified artifact")
    if service=="layout":
        return {"saw_stops":[job["strips"][row[0]] for row in artifact["cut"]]}
    if service=="data":
        return {"overload":sum(artifact["histogram"][7:])>30}
    return {"accepted":[r for i,r in enumerate(job["claims"]) if i not in artifact["invalid"]]}
