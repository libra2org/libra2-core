"""ALink/24 conformance: public arithmetic check and generated vectors for two readers.

Builds synthetic Market records, asks safe.py and safe.mjs the same question, and
requires byte-identical canonical answers plus the expected numbers. Amounts are
test octas. ``python conformance24.py [out.json]`` writes the vectors and verdicts.
"""

import json, os, subprocess, sys, hashlib, random

HERE = os.path.dirname(os.path.abspath(__file__))
NODE = os.environ.get("NODE") or "node"
PY = sys.executable
ZERO = "0" * 64


def addr(tag):
    return hashlib.sha256(b"ALink/24-vector:" + tag.encode()).hexdigest()


ROOT, CTRL, HEIR, WORKER, WORKER2, SUPPLIER, SUPPLIER2, KEEPER, KEEPER2, KEEPER3, OTHER = (
    addr(x) for x in ("root", "controller", "heir", "worker", "worker2", "supplier", "supplier2", "keeper", "keeper2", "keeper3", "other")
)
A_PRICE, A_COVER = 235_847, 111_267
A_EXPOSURE = A_PRICE + A_COVER  # 347,114
NOW = 1_800_000_000


def person(pid, role, gross=0, credit=900_000, ask=0, joined=True, retired=False, generation=1):
    return dict(
        id=pid, role=role, joined=joined, retired=retired, recovering=False, approved=True, confirmed=True,
        generation=generation, controller=pid, successor=HEIR, gross=gross, credit=credit, open=0,
        ask=ask, assembly=0, expiry=NOW + 3600,
    )


def job(jid, root, worker, supplier, lot, price, state, review=0, stage=1):
    return dict(
        id=jid, owner=root, root=root, worker=worker, supplier=supplier, lot=lot, stage=stage, state=state,
        price=price, review=review, expires=NOW + 600, parent=ZERO, generation=1, a=0, b=0, result=0, right=0,
    )


def cover(ceiling, closed, winner=ZERO):
    return dict(preferred=KEEPER if ceiling else ZERO, ceiling=ceiling, winner=winner, closed=closed)


def grant(root, agent, supplier, limit, used=0, until=NOW + 1800, revoked=False, accepted=True, generation=1):
    return dict(root=root, agent=agent, supplier=supplier, limit=limit, used=used, until=until, revoked=revoked, accepted=accepted, generation=generation)


def market(people, jobs, covers, grants, others_gross=0):
    people = list(people)
    if others_gross:
        people.append(person(OTHER, 1, gross=others_gross, credit=0))
    open_by = {}
    for j in jobs:
        if j["state"] < 4:
            open_by[j["root"]] = open_by.get(j["root"], 0) + 1
    for p in people:
        p["open"] = open_by.get(p["id"], 0)
    return dict(
        pin=addr("pin"), registrar=addr("registrar"), steward=addr("steward"), people=people, grants=grants, jobs=jobs,
        vault=4_000_000, reserve=4_000_000 - 20_000, bonds=20_000, protected=240_000, escrow=0, fees=0,
        bids=[dict(keeper=KEEPER, price=A_COVER, until=NOW + 1800, earned=0, drawn=0),
              dict(keeper=KEEPER2, price=132_886, until=NOW + 1800, earned=0, drawn=0),
              dict(keeper=KEEPER3, price=132_887, until=NOW + 1800, earned=0, drawn=0)], covers=covers, contingent=0,
    )


def base(root_gross=220_000, a_state=None, a_used=False, grant_until=NOW + 1800, grant_limit=A_EXPOSURE, others_gross=0, credit=900_000, extra=None):
    """The public example: 220,000 already consumed by a paid purchase; one restricted worker for lot A (lot 0)."""
    jobs = [job(addr("paid"), ROOT, WORKER2, SUPPLIER2, 5, 160_000, 4)]
    covers = [cover(60_000, NOW - 100, KEEPER)]
    if a_state is not None:
        jobs.append(job(addr("A"), ROOT, WORKER, SUPPLIER, 0, A_PRICE, a_state, review=0 if a_state != 5 else 0))
        covers.append(cover(A_COVER, 0 if a_state < 4 else NOW - 10, ZERO if a_state < 4 else KEEPER))
    if extra:
        jobs.append(extra[0]); covers.append(extra[1])
    people = [
        person(ROOT, 1, gross=root_gross, credit=credit),
        person(SUPPLIER, 2, ask=A_PRICE),
        person(SUPPLIER2, 2, ask=300_000),
        person(addr("supplier3"), 2, ask=132_886 + 277_114),  # ask 410,000
    ]
    grants = [grant(ROOT, WORKER, SUPPLIER, grant_limit, used=A_EXPOSURE if a_used else 0, until=grant_until)]
    return market(people, jobs, covers, grants, others_gross)


def proposal(price, ceiling, lot, supplier=SUPPLIER2, preferred=None):
    if preferred is None:
        preferred = {0: ZERO, A_COVER: KEEPER, 132_886: KEEPER2, 132_887: KEEPER3}.get(ceiling, KEEPER)
    return dict(price=price, ceiling=ceiling, lot=lot, supplier=supplier, preferred=preferred)


def policy(m, lots=(0,), max_exposure=A_EXPOSURE):
    """The pre-existing restriction: the worker may hold at most one unresolved purchase, for lot A only."""
    return dict(principal=ROOT, pin=m["pin"], workers={WORKER: dict(maxExposure=max_exposure, lots=list(lots))})


def vectors():
    v = []

    def q(**kw):
        kw.setdefault("policy", policy(kw["market"]))
        return kw

    # Row 1: A can still execute or executed unobserved.
    v.append(("row1-unresolved", q(market=base(), root=ROOT, time=NOW), "rootRemaining", 432_886))
    # Row 2: A proved booked, cumulative gross 567,114, grant consumed.
    v.append(("row2-booked", q(market=base(567_114, a_state=1, a_used=True), root=ROOT, time=NOW), "rootRemaining", 432_886))
    # Row 3: A booked then refunded (lifetime gross unchanged).
    v.append(("row3-refunded", q(market=base(567_114, a_state=5, a_used=True), root=ROOT, time=NOW), "rootRemaining", 432_886))
    # Row 4: A never booked and can no longer execute (grant expired at the authenticated ledger time).
    v.append(("row4-expired", q(market=base(grant_until=NOW - 1), root=ROOT, time=NOW), "rootRemaining", 780_000))
    # Row 5: common mandate has 410,000 left after accounting for A.
    v.append(("row5-mandate", q(market=base(others_gross=3_000_000 - 220_000 - A_EXPOSURE - 410_000), root=ROOT, time=NOW), "groupRemaining", 410_000))
    # Boundary: 432,886 allowed, 432,887 refused (price 300,000 from SUPPLIER2, ceiling carries the rest).
    v.append(("boundary-allow", q(market=base(), root=ROOT, time=NOW, proposal=proposal(300_000, 132_886, 1)), "allow", True))
    v.append(("boundary-refuse", q(market=base(), root=ROOT, time=NOW, proposal=proposal(300_000, 132_887, 1)), "allow", False))
    # Confirmed new purchase of 400,000 leaves 32,886 under the same worst case.
    extra = (job(addr("B"), ROOT, WORKER2, SUPPLIER2, 1, 300_000, 1), cover(100_000, 0))
    v.append(("after-400000", q(market=base(620_000, extra=extra), root=ROOT, time=NOW), "rootRemaining", 32_886))
    # Lot conflict: spare money, but lot 0 may be reserved by the hidden order.
    v.append(("lot-conflict", q(market=base(), root=ROOT, time=NOW, proposal=proposal(120_000, 0, 0)), "allow", False))
    # Removing the authenticated bound on A: reader must stop claiming 432,886.
    ub = base(grant_limit=1_000_000)
    # One hidden order is bounded natively by the supplier's fixed ask plus the largest call ceiling:
    # 780,000 - (235,847 + 200,000) = 344,153, which is below 432,886. Without the exit charter's
    # one-open-first-cut rule two hidden orders would be possible and the bound would be 0.
    v.append(("unbounded-grant", q(market=ub, root=ROOT, time=NOW, policy=policy(ub, lots=(0,), max_exposure=1_000_000)), "rootRemaining", 344_153))
    v.append(("unbounded-grant-xxii", q(market=ub, root=ROOT, time=NOW, charter="xxii", policy=policy(ub, lots=(0,), max_exposure=1_000_000)), "rootRemaining", 0))
    v.append(("unbounded-refuse", q(market=ub, root=ROOT, time=NOW, policy=policy(ub, lots=(0,), max_exposure=1_000_000), proposal=proposal(300_000, 132_886, 1)), "allow", False))
    v.append(("no-policy-all-lots", q(market=base(), root=ROOT, time=NOW, policy=None, proposal=proposal(300_000, 132_886, 1)), "allow", False))
    # Quote eligibility is tested separately from the numerical boundary.
    v.append(("stale-quote", q(market=base(), root=ROOT, time=NOW + 7200, proposal=proposal(300_000, 0, 1)), "allow", False))
    v.append(("wrong-ask", q(market=base(), root=ROOT, time=NOW, proposal=proposal(299_999, 0, 1)), "allow", False))
    # Contradictory evidence quarantines.
    bad = base(); bad["people"][0]["gross"] = 100_000
    v.append(("quarantine", q(market=bad, root=ROOT, time=NOW, proposal=proposal(300_000, 0, 1)), "quarantine", True))
    return v


def ask(reader, q):
    if reader == "py":
        cmd = [PY, "-I", os.path.join(HERE, "safe.py")]
    else:
        cmd = [NODE, os.path.join(HERE, "safe.mjs")]
    r = subprocess.run(cmd, input=json.dumps(q).encode(), capture_output=True, timeout=60)
    if r.returncode:
        raise RuntimeError(reader + ": " + r.stderr.decode()[-800:])
    return r.stdout.decode().strip()


def lookup(out, key):
    if key in ("allow", "quarantine"):
        return bool(out.get(key, False))
    if "bounds" in out:
        return out["bounds"][key]
    from safe import LIMIT, SPONSOR  # noqa: F401
    return None


def generated(seed=24, count=200):
    """Random markets; both readers must agree exactly on every op."""
    rng = random.Random(seed)
    out = []
    for i in range(count):
        gross = rng.choice([0, 220_000, 567_114, 800_000, 999_999])
        m = base(
            gross,
            a_state=rng.choice([None, 1, 2, 4, 5]),
            a_used=rng.random() < 0.5,
            grant_until=NOW + rng.choice([-1, 1, 1800]),
            grant_limit=rng.choice([A_EXPOSURE, 500_000, 1_000_000]),
            others_gross=rng.choice([0, 1_000_000, 2_400_000]),
            credit=rng.choice([0, 300_000, 900_000]),
        )
        if m["people"][0]["gross"] < sum(j["price"] for j in m["jobs"] if j["root"] == ROOT) + sum(c["ceiling"] for c in m["covers"]):
            m["people"][0]["gross"] = 999_999
        op = rng.choice(["decide", "actions", "possible"])
        q = dict(op=op, market=m, root=ROOT, time=NOW, policy=policy(m, lots=rng.choice([(0,), (0, 1), (2,)]), max_exposure=rng.choice([A_EXPOSURE, 1_000_000])) if rng.random() < 0.8 else None)
        if op == "decide":
            q["proposal"] = proposal(rng.choice([300_000, 299_999]), rng.choice([0, 132_886, 132_887]), rng.choice([0, 1, 2]))
        out.append((f"gen-{i:03d}", q, None, None))
    return out


def main(out_path=None):
    results = []
    ok = True
    for name, q, key, want in vectors() + generated():
        q.setdefault("op", "decide" if "proposal" in q else "possible")
        if q["op"] == "possible" and key in ("rootRemaining", "groupRemaining"):
            q["op"] = "decide"
            q["proposal"] = proposal(120_000, 0, 1)
        a, b = ask("py", q), ask("js", q)
        got = lookup(json.loads(a), key) if key else None
        agree = a == b
        passed = agree and (key is None or got == want)
        ok &= passed
        results.append(dict(name=name, op=q["op"], key=key, expected=want, python=got, agree=agree, status="PASS" if passed else "FAIL",
                            sha256=hashlib.sha256(a.encode()).hexdigest()))
        if not passed:
            print("FAIL", name, key, want, got, "agree" if agree else "DISAGREE", file=sys.stderr)
            if not agree:
                print(" py:", a[:600], "\n js:", b[:600], file=sys.stderr)
    summary = dict(vectors=len(results), passed=sum(r["status"] == "PASS" for r in results), status="PASS" if ok else "FAIL", results=results)
    if out_path:
        with open(out_path, "w") as f:
            json.dump(dict(summary=summary, cases=[dict(name=n, query=q) for n, q, _, _ in vectors()]), f, indent=1, sort_keys=True)
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
