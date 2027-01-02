"""One offered opportunity for a customer of the market trial. Decides from the live ledger and its own past."""
import time
from economy import LIMIT, GROUP, choose
from roles import ZERO, serial, check


def opportunity(p, q):
    need, gas, seen = q["need"], q["gas"], {k: tuple(v) for k, v in q["seen"].items()}
    m = p.state(); me = p.me(m); gross = sum(x["gross"] for x in m["people"]); now = p.now()
    offers = {"outside": (q["outside"], 0, True)}; names = {p.a[s]: s for s in ("forge", "mill")}
    slots = sum(g["root"] == p.id and g["accepted"] for g in m["grants"])
    for s in m["people"]:
        if s["id"] not in names or s["retired"] or s["expiry"] <= now: continue
        # A grant from before the exit is still listed, but the return will revoke it.
        live = not me["retired"] and any(g["root"] == p.id and g["supplier"] == s["id"] and g["accepted"] and not g["revoked"] for g in m["grants"])
        g = (gas["rejoin"] if me["retired"] else 0) + (0 if live else gas["grant"] + gas["consent"]) + gas["order"] + gas["close"]
        offers[names[s["id"]]] = (s["ask"], g, me["gross"] + s["ask"] <= LIMIT and gross + s["ask"] <= GROUP and (live or slots < 6))
    r = choose("adaptive", need, offers, seen); out = dict(route=r, offers=offers, gas=0, txs=[])
    if r not in names.values(): return out
    seller = p.a[r]; price = offers[r][0]

    def tx(*a):
        x = p.tx(*a); check(x["success"], x["execution"]); out["gas"] += x["gas"]; out["txs"].append(x); return x

    short = max(0, price - me["credit"])
    if me["retired"]:
        p.ask("registry"); p.ask("steward"); tx(p.name, "rejoin", p.id, short, 0, 0)
    else: check(not short, "credit")
    w, g = p.worker(p.state(), seller)
    if g is None:
        key = next(k for k, v in p.a.items() if v == w); until = now + 3000
        tx(p.name, "grant", p.id, w, seller, LIMIT, until); tx(key, "grant", p.id, w, seller, LIMIT, until)
    key = next(k for k, v in p.a.items() if v == w); job = serial(p.pin, w, need["lot"], ZERO, seller)
    tx(key, "order", job, seller, price, need["a"], need["b"], ZERO, need["lot"])
    while True:
        j = next(j for j in p.state()["jobs"] if j["id"] == job)
        if j["state"] == 2: tx(p.name, "consume", job); out.update(failed=False); break
        if j["state"] == 1 and p.now() > j["expires"] + 1: tx(p.name, "refund", job); out.update(failed=True); break
        time.sleep(0.4)
    return out
