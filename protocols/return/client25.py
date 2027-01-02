"""The returning customer's replacement client, Python path. Starts in an empty directory.

It is given a trust anchor, a principal, one need with an outside quote and the customer's own
past with that provider, and the address of the principal's signer. Everything else is read.

Evidence   the newest charter transaction is authenticated, then every version after it is
           opened against a certified ledger. "Complete through version E" and nothing stronger.
Decision   outside, or Libra2 including the full cost of coming back.
Progress   the stage is read from the ledger, never from a journal, so a client that dies at any
           point can be replaced by one that knows nothing.

    python client25.py            (trust.json in the current directory)
"""
import hashlib, http.client, json, os, signal, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in ("standard", "continuity", "stranger"): sys.path.insert(0, str(HERE.parent / p))
from effects import proof, check, wire
from native19 import get, short
from roles import serial, ZERO, normalize
from channel import load
sys.path.insert(0, str(HERE))
import calc

HOME = Path.cwd(); CHUNK = 2048


def save(name, v): Path(name).write_text(json.dumps(v, indent=1, sort_keys=True))


def tick(event, **data):
    with (HOME / "clock.ndjson").open("a") as f: print(json.dumps(dict(event=event, ms=time.time_ns() // 1000000, **data), sort_keys=True), file=f, flush=True)


def both(op, m, root, now, proposal=None):
    q = dict(op=op, market=m, root=root, time=now, charter="return")
    if proposal: q["proposal"] = proposal
    mine = calc.answer(q)
    p = subprocess.run([os.environ["NODE"], HERE / "calc.mjs"], input=wire(q), text=True, capture_output=True, timeout=30)
    check(p.returncode == 0 and p.stdout.strip() == mine, "the two calculators disagree"); return json.loads(mine)


def listed(c):
    """The newest charter transaction the endpoint admits to. Only a locator."""
    end = int(get(c["url"])["ledger_version"]) + 1
    while end:
        start = max(0, end - 100)
        for row in reversed(get(c["url"], f"/transactions?start={start}&limit={end - start}")):
            if row.get("type") == "user_transaction" and row.get("success") and "::lot::" in row.get("payload", {}).get("function", ""): return short(row["hash"])
        end = start
    raise ValueError("no charter transaction")


def span(c, a, b):
    f = HOME / "spans" / f"{a}-{b}-{len(list((HOME / 'spans').iterdir()))}.bcs"
    p = subprocess.run([Path(os.environ["BIN"]) / "agent-wallet", "stranger-span", HOME, c["pin"], c["waypoint"], c["addresses"]["publisher"], str(a), str(b), f], capture_output=True, timeout=300)
    check(p.returncode == 0, p.stderr.decode()[-300:]); return json.loads(p.stdout)


def boundary(c):
    """A Market proved current through a certified version, whatever the listing said."""
    h = first = listed(c); missed = []; links = 0; t0 = time.monotonic()
    v, m = proof(HOME, c, h); at = v["version"]; check(at >= c["minimum"], "older than the introduction")
    end = None
    while True:
        # The certificate, not the endpoint's word, says how far the ledger goes.
        s = span(c, at if end is None else end, (at if end is None else end) + 1); head = max(s["ledger_version"], s["to"]); writers = s["writers"]; links += s["links"]; end = s["to"]
        while end < head:
            s = span(c, end, min(head, end + CHUNK)); writers += s["writers"]; links += s["links"]; end = s["to"]
        if writers:
            # A charter transaction the listing did not show. Move to the newest one.
            at, h = writers[-1][0], short(writers[-1][1]); missed += [w[0] for w in writers]; v, m = proof(HOME, c, h)
            s = None; end = max(end, at); after = [w for w in writers if w[0] > at]; check(not after)
        now = s["ledger_time"] if s else v["ledger_time"]
        if not writers: break
    check(abs(time.time() - now) < 120, "the certified head is stale")
    out = dict(listed=first, locator=h, version=at, completeThrough=end, head=head, time=now, omitted=missed, links=links, took=round(1000 * (time.monotonic() - t0)))
    tick("boundary", **out); return dict(out, market=m)


def ask(c, op, **kw):
    """One request to the principal's signer. Under a declared fault this client is killed with the request in flight."""
    conn = http.client.HTTPConnection(c["signer"], timeout=150)
    try:
        conn.request("POST", "/", json.dumps(dict(op=op, **kw)), {"Content-Type": "application/json"}); tick("request", op=op)
        if c.get("cut") == op: os.kill(os.getpid(), signal.SIGKILL)
        out = json.loads(conn.getresponse().read(65536))
    finally: conn.close()
    check(out["ok"], op + ": " + str(out.get("reason"))); check(out.get("success", True), op + ": " + str(out.get("execution")))
    tick("answer", op=op, already=out.get("already", False), version=out.get("version"), gas=out.get("gas", 0)); c["gas"] += out.get("gas", 0); return out


def score(value, price, gas, misses, seen):
    n, f = 40 + 10 * seen, 11 + 10 * misses
    return (n - f) * (value - price) // n - gas


def choose(c, m, now):
    """Outside, or the best supplier at its real price plus the whole cost of returning."""
    need, me = c["need"], next(p for p in m["people"] if p["id"] == c["principal"]); g = c["returnCost"]; act = both("actions", m, c["principal"], now)
    back = next(a for a in act["actions"] if a["action"] == "return")
    o = need["outside"]; rows = [dict(route="outside", price=o["price"], gas=0, net=score(need["value"], o["price"], 0, *o["seen"]))]
    for s in m["people"]:
        if s["role"] != 2 or not calc.live(s) or s["expiry"] <= now + 120: continue
        why = ("lot consumed" if need["lot"] in act["proved"]["lotsHeld"] else "lifetime limit" if s["ask"] > back["remaining"] else "no worker slot" if back["slotsLeft"] < 1
               else "common mandate" if act["proved"]["groupGross"] + s["ask"] > calc.SPONSOR else None)
        seen = [0, sum(r["supplier"] == s["id"] and r["state"] >= 4 for r in act["proved"]["rows"])]; seen[0] = sum(r["supplier"] == s["id"] and r["state"] == 5 for r in act["proved"]["rows"])
        rows.append(dict(route=s["id"], price=s["ask"], gas=g, blocked=why, net=score(need["value"], s["ask"], g, *seen)))
    best = max((r for r in rows if not r.get("blocked")), key=lambda r: r["net"])
    out = dict(options=rows, chosen=best["route"], before=dict(gross=me["gross"], credit=me["credit"], generation=me["generation"], successor=me["successor"], slotsLeft=back["slotsLeft"], lotsHeld=act["proved"]["lotsHeld"], remaining=back["remaining"], dies=back["kills"]))
    save("decision.json", out); tick("decided", chosen=best["route"], net=best["net"]); return out


def main(c):
    c["gas"] = 0; tick("start"); root, need = c["principal"], c["need"]; d = boundary(c); m, now = d["market"], d["time"]
    save("scope.json", {k: v for k, v in d.items() if k != "market"}); first = None; done = []
    for _ in range(20):
        me = next(p for p in m["people"] if p["id"] == root); job = next((j for j in m["jobs"] if j["owner"] == root and j["lot"] == need["lot"]), None)
        mine = [g for g in m["grants"] if g["root"] == root and not g["revoked"] and g["until"] > now + 60]
        cheapest = min((s for s in m["people"] if s["role"] == 2 and calc.live(s) and s["expiry"] > now), key=lambda s: (s["ask"], s["id"]))
        if me["retired"] and me["joined"]:
            d1 = choose(c, m, now); first = d1["before"]
            if d1["chosen"] == "outside": save("result.json", dict(outcome="outside", gas=0)); return
            ask(c, "registry"); done.append("registry")
        elif me["retired"] and not me["approved"]: ask(c, "steward"); done.append("steward")
        elif me["retired"]: ask(c, "rejoin", deposit=max(0, cheapest["ask"] - me["credit"])); done.append("rejoin")
        elif job is None:
            s = next((p for g in mine for p in m["people"] if p["id"] == g["supplier"]), cheapest); g = next((g for g in mine if g["supplier"] == s["id"]), None)
            dec = both("decide", m, root, now, dict(price=s["ask"], ceiling=0, lot=need["lot"], supplier=s["id"], preferred=ZERO, **(dict(via=g["agent"]) if g else {})))
            check(dec["allow"], dec["reason"])
            if g is None: ask(c, "grant", supplier=s["id"], limit=s["ask"], until=now + 600); done.append("grant")
            elif not g["accepted"]: ask(c, "consent", supplier=s["id"]); done.append("consent")
            else: ask(c, "order", supplier=s["id"], price=s["ask"], a=need["a"], b=need["b"], lot=need["lot"]); done.append("order")
        elif job["state"] == 1:
            check(now <= job["expires"], "undelivered"); time.sleep(0.5)
        elif job["state"] == 2:
            # The product is used before it is paid for.
            check(job["result"] == need["a"] + 2 and job["right"] == need["b"] + 4, "defective"); ask(c, "consume", job=job["id"]); done.append("consume")
        else: break
        d = boundary(c); m, now = d["market"], d["time"]
    check(job and job["state"] == 4, "no used product"); acts = both("proved", m, root, now)
    save("result.json", dict(outcome="used", job=job["id"], price=job["price"], supplier=job["supplier"], did=done, gas=c["gas"], completeThrough=d["completeThrough"], version=d["version"], before=first,
                             after=dict(gross=me["gross"], remaining=calc.LIMIT - me["gross"], credit=me["credit"], generation=me["generation"], successor=me["successor"], lotsHeld=acts["lotsHeld"], slotsLeft=6 - calc.slots(m, root), open=me["open"])))
    tick("done")


if __name__ == "__main__":
    Path("proofs").mkdir(exist_ok=True); Path("spans").mkdir(exist_ok=True); main(load("trust.json"))
