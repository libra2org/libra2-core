"""Exhaustive possible-histories model for ALink/25: dormant rights, exit and return.

XXIV's grid contained no supplier succession, no unaccepted proposal and no customer whose
credit was smaller than its remaining lifetime authority. This one does. The same verdict is
asked of the published v0.24.0 calculator and of calc.py. A proposal B is safe only if B
executes, and never turns an otherwise lawful hidden order into an abort, in every schedule.
Bounded enumeration only. ``python model25.py [out.json]``.
"""
import importlib.util, itertools, json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


calc = module("calc25", HERE / "calc.py")
old = module("calc24", HERE.parent / "exit/safe.py")
U, NOW, FAR = 100_000, 1_800_000_000, 1_800_001_000
ID = {n: ("%02x" % i) * 32 for i, n in enumerate("P Q W1 W2 SA SB2 SB3 K PIN REG STE OLD".split(), 17)}
ZERO = "0" * 64


class Abort(Exception):
    pass


def person(n, role, gross=0, credit=0, ask=0, **kw):
    return dict(dict(id=ID[n], role=role, joined=True, retired=False, recovering=False, approved=True, confirmed=True, generation=1, controller=ID[n],
                     successor=ZERO, gross=gross, credit=credit, open=0, ask=ask, assembly=0, expiry=FAR), **kw)


def row(m, worker, supplier, lot, price, state):
    m["jobs"].append(dict(id="%064x" % (len(m["jobs"]) + 1), owner=ID["P"], root=ID["P"], worker=worker, supplier=supplier, lot=lot, stage=1, state=state,
                          price=price, review=0, expires=NOW - 1, parent=ZERO, generation=1, a=0, b=0, result=0, right=0))
    m["covers"].append(dict(preferred=ZERO, ceiling=0, winner=ZERO, closed=0 if state < 4 else NOW - 5))


def market(c):
    gross = c["paid"] * U + (2 * U if c["open"] else 0)
    customer = person("P", 1, gross, c["credit"] * U, retired=c["customer"] == "retired")
    sa = person("SA", 2, ask=3 * U, recovering=c["supplier"] == "recovering", retired=c["supplier"] == "retired")
    m = dict(pin=ID["PIN"], registrar=ID["REG"], steward=ID["STE"], jobs=[], covers=[], bids=[], vault=0, reserve=3_975_000, bonds=25_000, protected=240_000,
             escrow=0, fees=0, contingent=0, people=[customer, person("Q", 1, c["others"] * U), sa, person("SB2", 2, ask=2 * U), person("SB3", 2, ask=3 * U)],
             grants=[dict(root=ID["P"], agent=ID["W1"], supplier=ID["SA"], limit=c["limit"] * U, used=0, until=FAR if c["grant"] != "expired" else NOW - 1,
                          revoked=c["grant"] == "revoked", accepted=c["grant"] != "proposed", generation=1)])
    if c["paid"]:
        row(m, ID["OLD"], ID["SB2"], 5, c["paid"] * U, 4)
    if c["open"]:
        row(m, ID["OLD"], ID["SB2"], 4, 2 * U, 1); customer["open"] = 1
    return m


def book(m, worker, supplier, lot, price):
    x = m["people"][0]; s = next(p for p in m["people"] if p["id"] == supplier); g = next((g for g in m["grants"] if g["agent"] == worker), None)
    if not g or not g["accepted"] or g["revoked"] or g["generation"] != x["generation"] or g["supplier"] != supplier or not calc.live(x) or not calc.live(s): raise Abort("AUTH")
    if NOW >= g["until"] or NOW >= s["expiry"]: raise Abort("TIME")
    if g["used"] + price > g["limit"] or x["gross"] + price > 10 * U or x["open"] >= 2: raise Abort("CAP")
    if sum(p["gross"] for p in m["people"]) + price > 30 * U: raise Abort("GROUP_CAP")
    if price > x["credit"]: raise Abort("MONEY")
    if s["ask"] != price: raise Abort("DATA")
    if any(j["lot"] == lot and j["state"] != 5 for j in m["jobs"]): raise Abort("STATE")
    if any(j["worker"] == worker and j["state"] < 4 for j in m["jobs"]) or sum(j["supplier"] == supplier and j["state"] < 4 for j in m["jobs"]) >= 3: raise Abort("CAP")
    row(m, worker, supplier, lot, price, 1)
    g["used"] += price; x["credit"] -= price; x["gross"] += price; x["open"] += 1


def step(m, e, naive):
    kind = e[0]; x = m["people"][0]; sa = m["people"][2]
    if kind == "A": book(m, ID["W1"], ID["SA"], e[1], 3 * U)
    elif kind == "refund":
        j = next(j for j in m["jobs"] if j["worker"] == ID["OLD"] and j["state"] == 1); j["state"] = 5; x["credit"] += j["price"]; x["open"] -= 1
        m["covers"][m["jobs"].index(j)]["closed"] = NOW
    elif kind == "consent": m["grants"][0]["accepted"] = True
    elif kind == "ratify": sa["recovering"] = False; sa["generation"] = 2
    elif kind == "supplier-return":
        sa["retired"] = False
        if not naive: m["grants"][0]["revoked"] = True
    elif kind == "customer-return":
        x["retired"] = False; x["credit"] += 5 * U
        if not naive: m["grants"][0]["revoked"] = True
    elif kind == "B":
        m["grants"].append(dict(root=ID["P"], agent=ID["W2"], supplier=e[2], limit=e[3], used=0, until=FAR, revoked=False, accepted=True, generation=1))
        book(m, ID["W2"], e[2], e[1], e[3])


def run(c, schedule, naive):
    m = market(c); out = {}
    for e in schedule:
        try: step(m, e, naive); out[e[0]] = "ok"
        except Abort as a: out[e[0]] = str(a)
    return out


def events(c):
    ev = [("A", lot) for lot in c["lots"]]
    if c["open"]: ev.append(("refund",))
    if c["grant"] == "proposed": ev.append(("consent",))
    if c["supplier"] == "recovering": ev.append(("ratify",))
    if c["supplier"] == "retired": ev.append(("supplier-return",))
    return ev


def schedules(c):
    ev = events(c)
    for n in range(len(ev) + 1):
        for s in itertools.permutations(ev, n):
            if sum(e[0] == "A" for e in s) <= 1: yield list(s)


def truth(c, b, naive=False):
    for s in schedules(c):
        base = run(c, s, naive)
        for at in range(len(s) + 1):
            got = run(c, s[:at] + [b] + s[at:], naive)
            if got["B"] != "ok": return False, dict(schedule=s, at=at, outcome=got)
            if base.get("A") == "ok" and got["A"] != "ok": return False, dict(schedule=s, at=at, outcome=got)
    return True, None


def grid():
    keys = dict(paid=(0, 3), open=(False, True), credit=(2, 3, 5, 10), others=(0, 21), limit=(3, 10), grant=("live", "proposed", "revoked", "expired"),
                supplier=("active", "recovering", "retired"), customer=("active",), lots=((0,), (0, 1)))
    for v in itertools.product(*keys.values()):
        c = dict(zip(keys, v))
        if c["credit"] + c["paid"] + 2 * c["open"] <= 10: yield c


def main(out):
    tally = {n: dict(unsafe=0, unnecessary=0, allowed=0, smallest=None) for n in ("v0.24.0", "v0.25.0")}
    cases = safe = naive_revivals = 0; by = {}
    for c in grid():
        m = market(c); pol = dict(principal=ID["P"], pin=m["pin"], workers={ID["W1"]: dict(maxExposure=10 * U, lots=list(c["lots"]))})
        for price, sup in ((2 * U, "SB2"), (3 * U, "SB3")):
            for lot in (0, 1):
                cases += 1; ok, why = truth(c, ("B", lot, ID[sup], price)); safe += ok
                if ok and c["supplier"] == "retired" and not truth(c, ("B", lot, ID[sup], price), True)[0]: naive_revivals += 1
                prop = dict(price=price, ceiling=0, lot=lot, supplier=ID[sup], preferred=ZERO)
                for name, d in (("v0.24.0", old.decide(m, ID["P"], prop, NOW, "exit", pol)), ("v0.25.0", calc.decide(m, ID["P"], prop, NOW, "return", pol))):
                    t = tally[name]; t["allowed"] += d["allow"]
                    if d["allow"] and not ok:
                        t["unsafe"] += 1
                        if name == "v0.24.0":
                            k = "supplier recovering" if c["supplier"] == "recovering" else "consent in flight" if c["grant"] == "proposed" else "refund restores credit" if c["open"] else "other"
                            by[k] = by.get(k, 0) + 1
                        size = len(why["schedule"]), sum(map(bool, (c["paid"], c["open"], c["others"])))
                        if t["smallest"] is None or size < tuple(t["smallest"]["size"]): t["smallest"] = dict(size=size, case=c, proposal=prop, witness=why)
                    if ok and not d["allow"]: t["unnecessary"] += 1
    r = dict(status="PASS" if tally["v0.25.0"]["unsafe"] == 0 and tally["v0.24.0"]["unsafe"] else "FAIL", cases=cases, modelSafe=safe, calculators=tally,
             v24UnsafeByCause=by, naiveReturnRevivals=naive_revivals,
             scope="one customer, hidden worker, recovering or retired supplier, late consent, refund, supplier return; bounded grid")
    if out: Path(out).write_text(json.dumps(r, indent=1, sort_keys=True))
    print(json.dumps({**r, "calculators": {k: {a: b for a, b in v.items() if a != "smallest"} for k, v in tally.items()}}))
    return r["status"] != "PASS"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
