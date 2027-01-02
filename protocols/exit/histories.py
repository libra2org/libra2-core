"""Exhaustive possible-histories reference model for ALink/24 decisions.

Two clients, two workers, two material rights, a shared cap, a delayed message, an abort,
a keeper and a revocation. Every reachable history consistent with what the recovering
client actually saw is enumerated against a faithful miniature of the charter's
enforcement point. A proposal is safe only if, in every such history, it executes and
never turns a lawful hidden order that would otherwise have executed into an abort.

The implementation under test is safe.py (and, through safe.py's conformance, safe.mjs).
Bounded enumeration proves nothing beyond its grid; the grid and a random extension are
both reported. ``python histories.py [out.json] [--random N]``.
"""

import hashlib, itertools, json, random, sys, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import safe

U = 100_000
NOW = 1_800_000_000
FAR = NOW + 1000


def addr(tag):
    return hashlib.sha256(b"ALink/24-model:" + tag.encode()).hexdigest()


P, Q, W1, W2, SA, K = (addr(x) for x in ("P", "Q", "W1", "W2", "SA", "K"))
SB = {u: addr("SB%d" % u) for u in (2, 3, 4)}
ZERO = "0" * 64


def person(pid, role, gross=0, credit=10 * U, ask=0, **kw):
    p = dict(id=pid, role=role, joined=True, retired=False, recovering=False, approved=True, confirmed=True, generation=1,
             controller=pid, successor=ZERO, gross=gross, credit=credit, open=0, ask=ask, assembly=0, expiry=FAR)
    p.update(kw)
    return p


def job(jid, root, worker, supplier, lot, price, state, ceiling=0):
    return (dict(id=jid, owner=root, root=root, worker=worker, supplier=supplier, lot=lot, stage=1, state=state, price=price,
                 review=0, expires=NOW - 1, parent=ZERO, generation=1, a=0, b=0, result=0, right=0),
            dict(preferred=K if ceiling else ZERO, ceiling=ceiling, winner=ZERO, closed=0 if state < 4 else NOW - 5))


# --- the enforcement point, in miniature --------------------------------------------
class Abort(Exception):
    pass


def book(m, root, worker, supplier, lot, price, ceiling, time=NOW):
    """institution::lot::book under the exit charter, for the rules the model exercises."""
    g = next((g for g in m["grants"] if g["agent"] == worker), None)
    if g is None:
        raise Abort("AUTH:no-grant")
    x = next(p for p in m["people"] if p["id"] == root)
    if g["root"] != root or g["revoked"] or g["generation"] != x["generation"] or g["supplier"] != supplier or not g["accepted"]:
        raise Abort("AUTH:grant")
    if not (time < g["until"]):
        raise Abort("TIME:grant")
    e = price + ceiling
    if g["used"] + e > g["limit"] or x["gross"] + e > 10 * U or x["open"] >= 2:
        raise Abort("CAP:authorize")
    if sum(p["gross"] for p in m["people"]) + e > 30 * U:
        raise Abort("GROUP_CAP")
    if e > x["credit"]:
        raise Abort("MONEY:credit")
    busy = 0
    for j in m["jobs"]:
        if (j["state"] != 5 or j["review"] != 0) and j["stage"] == 1 and j["owner"] == root and j["lot"] == lot:
            raise Abort("STATE:lot")
        if j["supplier"] == supplier and j["state"] < 4:
            busy += 1
        if j["worker"] == worker and j["stage"] == 1 and j["state"] < 4:
            raise Abort("CAP:one-open-per-worker")
    if busy >= 3:
        raise Abort("CAP:busy")
    jid = addr("job:%s:%d:%d:%d" % (worker, lot, price, len(m["jobs"])))
    j, c = job(jid, root, worker, supplier, lot, price, 1, ceiling)
    m["jobs"].append(j)
    m["covers"].append(c)
    g["used"] += e
    x["credit"] -= e
    x["gross"] += e
    x["open"] += 1
    return jid


def refund(m, jid):
    i = next(i for i, j in enumerate(m["jobs"]) if j["id"] == jid)
    j, c = m["jobs"][i], m["covers"][i]
    assert j["state"] == 1
    x = next(p for p in m["people"] if p["id"] == j["root"])
    x["open"] -= 1
    x["credit"] += j["price"] + c["ceiling"]
    j["state"] = 5
    c["closed"] = NOW


def suspend(m, worker):
    next(g for g in m["grants"] if g["agent"] == worker)["revoked"] = True


# --- observations -------------------------------------------------------------------
def market(paid, open_row, w1, q_gross):
    people = [person(P, 1), person(Q, 1, gross=q_gross * U, credit=(10 - min(q_gross, 10)) * U), person(SA, 2, ask=3 * U), person(K, 4)]
    people += [person(SB[u], 2, ask=u * U) for u in SB]
    jobs, covers = [], []
    gross = 0
    if paid:
        j, c = job(addr("paid"), P, W2, SB[2], 2, paid * U, 4)
        jobs.append(j); covers.append(c); gross += paid * U
    used = 0
    if open_row:
        j, c = job(addr("open"), P, W1, SA, 0, 3 * U, 1)
        jobs.append(j); covers.append(c); gross += 3 * U; used = 3 * U
    p = people[0]
    p["gross"], p["credit"], p["open"] = gross, 10 * U - gross, 1 if open_row else 0
    state, limit = w1
    grants = [dict(root=P, agent=W1, supplier=SA, limit=limit * U, used=used, until=FAR if state != "expired" else NOW - 1,
                   revoked=state == "revoked", accepted=True, generation=1)]
    return dict(pin=addr("pin"), registrar=addr("registrar"), steward=addr("steward"), people=people, grants=grants, jobs=jobs, covers=covers,
                vault=4_000_000, reserve=3_980_000, bonds=20_000, protected=240_000, escrow=0, fees=0,
                bids=[dict(keeper=K, price=U, until=FAR, earned=0, drawn=0)], contingent=0)


def policy_for(m, m1, lots):
    return dict(principal=P, pin=m["pin"], workers={W1: dict(maxExposure=m1 * U, lots=lots)})


def hidden_orders(m, pol):
    """Every lawful hidden first cut from W1 consistent with the precommitment and the snapshot."""
    g = m["grants"][0]
    x = m["people"][0]
    if g["revoked"] or g["until"] <= NOW:
        return []
    rule = pol["workers"][W1]
    out = []
    # A keeper may re-bid at any time, so a hidden call ceiling ranges up to the charter maximum.
    for ceiling in (0, 1, 2):
        e = 3 * U + ceiling * U
        if e <= min(g["limit"] - g["used"], rule["maxExposure"]):
            for lot in rule["lots"]:
                out.append(dict(price=3 * U, ceiling=ceiling * U, lot=lot))
    return out


def histories(m, hidden):
    """Event schedules: the keeper may refund an open row; a hidden order may arrive or never."""
    open_ids = [j["id"] for j in m["jobs"] if j["state"] == 1]
    keeper = [[]] + [[("refund", i)] for i in open_ids]
    arrivals = [[]] + [[("A", h)] for h in hidden]
    for k in keeper:
        for a in arrivals:
            events = k + a
            seen = set()
            for perm in itertools.permutations(range(len(events))):
                if perm in seen:
                    continue
                seen.add(perm)
                yield [events[i] for i in perm]


def run(m, schedule, b=None, at=None):
    """Execute a schedule with the proposal inserted at position `at`. Returns outcomes."""
    m = json.loads(json.dumps(m))
    out = dict(B=None, A=None)
    events = list(schedule)
    if b is not None:
        events.insert(at, ("B", b))
    for kind, x in events:
        if kind == "refund":
            refund(m, x)
        elif kind == "A":
            try:
                book(m, P, W1, SA, x["lot"], x["price"], x["ceiling"])
                out["A"] = "ok"
            except Abort as e:
                out["A"] = str(e)
        else:
            # The plan for B: one fresh bounded grant from the principal's signer, then the order.
            if not any(g["agent"] == W2 for g in m["grants"]):
                m["grants"].append(dict(root=P, agent=W2, supplier=x["supplier"], limit=x["price"] + x["ceiling"], used=0, until=FAR, revoked=False, accepted=True, generation=1))
            try:
                book(m, P, W2, x["supplier"], x["lot"], x["price"], x["ceiling"])
                out["B"] = "ok"
            except Abort as e:
                out["B"] = str(e)
    return out


def model_safe(m, pol, b):
    """Safe iff B executes in every history and never converts a lawful hidden order into an abort."""
    hidden = hidden_orders(m, pol)
    worst = None
    for schedule in histories(m, hidden):
        without = run(m, schedule)
        for at in range(len(schedule) + 1):
            with_b = run(m, schedule, b, at)
            if with_b["B"] != "ok":
                return False, dict(schedule=schedule, at=at, outcome=with_b, reason="B aborts")
            if without["A"] == "ok" and with_b["A"] != "ok":
                return False, dict(schedule=schedule, at=at, outcome=with_b, reason="B makes the hidden order abort")
            worst = with_b
    return True, worst


def grid():
    for paid in (0, 2, 5):
        for open_row in (False, True):
            for w1 in (("live", 4), ("live", 6), ("live", 10), ("revoked", 10), ("expired", 10)):
                for m1 in (4, 6, 10):
                    for lots in ([0], [0, 1]):
                        for q_gross in (0, 22):
                            m = market(paid, open_row, w1, q_gross)
                            pol = policy_for(m, m1, lots)
                            for price in (2, 3, 4):
                                for lot in (0, 1):
                                    b = dict(price=price * U, ceiling=0, lot=lot, supplier=SB[price], preferred=ZERO)
                                    yield dict(paid=paid, open=open_row, w1=w1, m1=m1, lots=lots, qGross=q_gross, price=price, lot=lot), m, pol, b


def compare(cases):
    rows, unsafe, unnecessary, safe_n, allowed_n = [], [], [], 0, 0
    for label, m, pol, b in cases:
        ok, witness = model_safe(m, pol, b)
        d = safe.decide(m, P, b, NOW, "exit", pol)
        safe_n += ok
        allowed_n += d["allow"]
        row = dict(case=label, modelSafe=ok, implAllow=d["allow"], reason=d.get("reason"), witness=witness if not ok else None)
        rows.append(row)
        if d["allow"] and not ok:
            unsafe.append(row)
        if ok and not d["allow"]:
            unnecessary.append(row)
    size = lambda r: (r["case"].get("paid", 0) > 0) + r["case"].get("open", False) + len(r["case"].get("lots", [])) + (r["case"].get("qGross", 0) > 0)
    return dict(cases=len(rows), modelSafe=safe_n, implAllowed=allowed_n, unsafeAllows=len(unsafe), unnecessaryRefusals=len(unnecessary),
                progress=(allowed_n / safe_n) if safe_n else None,
                minimalUnsafe=sorted(unsafe, key=size)[:5], minimalUnnecessary=sorted(unnecessary, key=size)[:5],
                refusalReasons=sorted({r["reason"] for r in unnecessary}))


def random_cases(n, seed=24):
    rng = random.Random(seed)
    for i in range(n):
        paid = rng.choice([0, 1, 2, 3, 5, 7])
        open_row = rng.random() < 0.5
        w1 = (rng.choice(["live", "live", "revoked", "expired"]), rng.choice([3, 4, 5, 6, 8, 10]))
        m = market(paid, open_row, w1, rng.choice([0, 10, 22, 26]))
        pol = policy_for(m, rng.choice([3, 4, 6, 10]), rng.choice([[0], [1], [0, 1]]))
        price = rng.choice([2, 3, 4])
        b = dict(price=price * U, ceiling=0, lot=rng.choice([0, 1]), supplier=SB[price], preferred=ZERO)
        yield dict(random=i, paid=paid, open=open_row, w1=w1, m1=pol["workers"][W1]["maxExposure"] // U, lots=pol["workers"][W1]["lots"],
                   qGross=m["people"][1]["gross"] // U, price=price, lot=b["lot"]), m, pol, b


def main(argv):
    out_path = next((a for a in argv if not a.startswith("--")), None)
    n_random = int(argv[argv.index("--random") + 1]) if "--random" in argv else 400
    exhaustive = compare(grid())
    extended = compare(random_cases(n_random))
    verdict = "PASS" if exhaustive["unsafeAllows"] == 0 and extended["unsafeAllows"] == 0 else "FAIL"
    report = dict(status=verdict, exhaustive=exhaustive, random=extended,
                  scope="two clients, two workers, two lots, shared cap, delayed message, abort, keeper refund, revocation; bounded grid only")
    if out_path:
        with open(out_path, "w") as f:
            json.dump(report, f, indent=1, sort_keys=True)
    print(json.dumps({k: (v if k != "exhaustive" and k != "random" else {kk: vv for kk, vv in v.items() if not kk.startswith("minimal")}) for k, v in report.items()}, indent=1))
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
