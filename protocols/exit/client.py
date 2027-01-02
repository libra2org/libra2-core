"""Replacement client, Python path. Starts empty: a trust anchor, a principal, a scope.

No order identifier, journal, receipt or hint enters this directory. Every number comes
from one authenticated Market boundary; every decision is taken twice, by safe.py and by
safe.mjs, and both answers must match byte for byte before anything is signed. Signing
happens only through the principal's own signer interface. Modes: ``replace``, ``outside``.
"""

import hashlib, http.client, importlib.util, json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in ("standard", "continuity", "stranger"):
    sys.path.insert(0, str(HERE.parent / p))
from effects import proof, one, check, wire
from native19 import get, short
from roles import serial, ZERO, normalize
from channel import save, load
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

sys.path.insert(0, str(HERE))
import safe

HOME = Path.cwd()
CLOCK = []


def tick(event, **data):
    CLOCK.append(dict(event=event, ns=time.time_ns(), **data))
    with (HOME / "clock.ndjson").open("a") as f:
        print(json.dumps(CLOCK[-1], sort_keys=True), file=f, flush=True)


def second(q):
    p = subprocess.run([os.environ["NODE"], HERE / "safe.mjs"], input=wire(q), text=True, capture_output=True, timeout=30)
    check(p.returncode == 0, p.stderr[-400:])
    return p.stdout.strip()


def both(op, m, root, time_, policy, proposal=None, charter="exit"):
    q = dict(op=op, market=m, root=root, time=time_, policy=policy, charter=charter)
    if proposal is not None:
        q["proposal"] = proposal
    try:
        if op == "decide":
            mine = safe.decide(m, root, proposal, time_, charter, policy)
        elif op == "actions":
            mine = safe.actions(m, root, time_, charter, policy)
        elif op == "possible":
            mine = safe.possible(m, root, time_, charter, policy)
        else:
            mine = safe.proved(m, root)
    except safe.Refusal as e:
        mine = dict(allow=False, quarantine=True, reason=str(e))
    a = json.dumps(mine, sort_keys=True, separators=(",", ":"))
    b = second(q)
    check(a == b, "the two readers disagree: " + a[:300] + " | " + b[:300])
    return mine


def verify_policy(c):
    """A precommitment signed by the principal's controller before the first order."""
    pol = c.get("policy")
    if pol is None:
        return None
    pk = bytes.fromhex(pol["publicKey"])
    check(hashlib.sha3_256(pk + b"\0").hexdigest() == c["principal"], "policy signer is not the controller")
    data = json.dumps(pol["policy"], sort_keys=True, separators=(",", ":")).encode()
    Ed25519PublicKey.from_public_bytes(pk).verify(bytes.fromhex(pol["signature"]), b"ALink/24-policy\0" + data)
    check(pol["policy"]["principal"] == c["principal"] and pol["policy"]["pin"] == c["pin"], "policy binding")
    return pol["policy"]


def one_unit(m, root, now, policy, base):
    """Matched one-unit-over pair on the live boundary with counterfactual quotes.

    Only the quoted price and ceiling change; every proved and possible fact stays. The
    target exposure is the lifetime remaining after hidden orders, plus one unit.
    """
    hidden = set(both("possible", m, root, now, policy).get("suppliersHidden", {}))
    free = [q["id"] for q in m["people"] if q["role"] == 2 and q["joined"] and not q["retired"] and q["expiry"] > now and q["id"] not in hidden]
    if not free:
        return dict(reachable=False, reason="every live supplier is bound to a live grant; its ask also bounds the hidden order")
    base = dict(base, supplier=free[0])
    bounds = both("decide", m, root, now, policy, base)["bounds"]
    target = bounds["rootRemaining"] + 1
    if target > 450_000 + 200_000 or target < 120_000:
        return dict(reachable=False, target=target, reason="outside the charter's price and ceiling ranges")
    out = dict(reachable=True, target=target, keeper="11" * 32, supplier=free[0])
    for name, total in (("over", target), ("under", target - 1)):
        price = min(450_000, total)
        ceiling = total - price
        mm = json.loads(json.dumps(m))
        for q in mm["people"]:
            if q["id"] == base["supplier"]:
                q["ask"] = price
        mm["bids"] = [b for b in mm["bids"] if b["keeper"] != out["keeper"]] + [dict(keeper=out["keeper"], price=ceiling, until=now + 3600, earned=0, drawn=0)]
        prop = dict(base, price=price, ceiling=ceiling, preferred=out["keeper"] if ceiling else ZERO)
        out[name] = dict(both("decide", mm, root, now, policy, prop), proposal=prop, counterfactual="supplier ask and keeper quote only")
    return out


def discover(c):
    """One authenticated boundary, no identifier. The latest charter transaction, whatever it is."""
    url = c["url"]
    head = get(url)
    end = int(head["ledger_version"]) + 1
    for _ in range(60):
        start = max(0, end - 16)
        page = get(url, f"/transactions?start={start}&limit={end - start}")
        for row in reversed(page):
            if row.get("type") != "user_transaction" or not row.get("success"):
                continue
            if "::lot::" not in row.get("payload", {}).get("function", ""):
                continue
            h = short(row["hash"])
            v, m = proof(HOME, c, h)
            # The Market changes only through charter transactions, so the latest one is the
            # exact current state. Its ledger info must postdate the introduction, and the
            # state itself must postdate the signed precommitment.
            check(v["version"] >= c["minimum"] and v["ledger_version"] >= c["introduced"], "boundary older than the introduction")
            return dict(locator=h, version=v["version"], ledgerVersion=v["ledger_version"], time=v["ledger_time"], market=m)
        if not start:
            break
        end = start
    raise ValueError("no authenticated boundary")


def authority(c, **req):
    conn = http.client.HTTPConnection(c["authority"], timeout=120)
    try:
        conn.request("POST", "/", json.dumps(req), {"Content-Type": "application/json"})
        r = conn.getresponse()
        out = json.loads(r.read(65536))
    finally:
        conn.close()
    tick("authority", op=req.get("op"), ok=out.get("ok"), reason=out.get("reason"))
    return out


def market_now(c):
    m = normalize(get(c["url"], "/accounts/0x" + c["addresses"]["publisher"] + "/resource/0x" + c["addresses"]["publisher"] + "::lot::Market")["data"])
    check(m["pin"] == c["pin"])
    return m


def wait_state(c, job, states, timeout=90):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        m = market_now(c)
        j = next((x for x in m["jobs"] if x["id"] == job), None)
        if j and j["state"] in states:
            return j
        time.sleep(0.5)
    raise TimeoutError("job state")


def replace(c):
    tick("start")
    policy = verify_policy(c)
    root = c["principal"]
    d = discover(c)
    m, now = d["market"], d["time"]
    tick("boundary", version=d["version"], ledgerTime=now, locator=d["locator"])
    facts = both("proved", m, root, now, policy)
    could = both("possible", m, root, now, policy)
    acts = both("actions", m, root, now, policy)
    save("scope.json", dict(boundary=dict(version=d["version"], time=now, locator=d["locator"]), proved=facts, possible=could, actions=acts["actions"]))
    need = c["need"]
    suppliers = sorted((p["ask"], p["id"]) for p in m["people"] if p["role"] == 2 and p["joined"] and not p["retired"] and p["expiry"] > now)
    hidden_lots = could["lotsHidden"]
    decisions = {}
    chosen = None
    for ask, sid in suppliers:
        prop = dict(price=ask, ceiling=0, lot=need["lot"], supplier=sid, preferred=ZERO)
        dec = both("decide", m, root, now, policy, prop)
        decisions.setdefault("positive", []).append(dict(proposal=prop, decision=dec))
        if dec["allow"] and chosen is None:
            chosen = prop
    # Matched negative controls: only the binding resource changes.
    unbounded = json.loads(json.dumps(policy))
    for w in unbounded["workers"].values():
        w["maxExposure"] = 1_000_000
    base = chosen or dict(price=suppliers[0][0], ceiling=0, lot=need["lot"], supplier=suppliers[0][1], preferred=ZERO)
    decisions["negative-exposure"] = both("decide", m, root, now, unbounded, base)
    decisions["negative-lot"] = both("decide", m, root, now, policy, dict(base, lot=hidden_lots[0] if hidden_lots else 0))
    decisions["one-unit"] = one_unit(m, root, now, policy, base)
    everything = json.loads(json.dumps(policy))
    for w in everything["workers"].values():
        w["lots"] = list(range(6))
    decisions["wait"] = both("decide", m, root, now, everything, base)
    tick("decided", positive=bool(chosen), negativeExposure=decisions["negative-exposure"]["allow"], negativeLot=decisions["negative-lot"]["allow"], wait=decisions["wait"]["allow"])
    # The wait world is a wait world only while an order can still be hidden; once A is proved
    # (posted arm) nothing overlaps and the cautious wait must not be imposed.
    hidden_possible = bool(could["lotsHidden"]) or could["openHidden"] > 0
    decisions["hiddenPossible"] = hidden_possible
    save("decisions.json", decisions)
    ou = decisions["one-unit"]
    check(not decisions["negative-lot"]["allow"], "a negative control was allowed")
    check(decisions["wait"]["allow"] == (not hidden_possible), "wait world verdict contradicts the hidden bound")
    check(ou["reachable"] is False or (ou["over"]["allow"] is False and ou["under"]["allow"] is True), "the one-unit pair did not split")
    if chosen is None:
        save("purchase.json", dict(outcome="declined", reason="no supplier affordable in every history", need=need))
        tick("declined")
        return exit_lawfully(c, policy, root)
    # Execute B through the signer interface. The fresh worker has one bounded grant.
    g = authority(c, op="grant", supplier=chosen["supplier"], limit=chosen["price"], until=now + 600)
    check(g["ok"], g.get("reason"))
    worker = g["worker"]
    job = serial(c["pin"], worker, chosen["lot"], ZERO, chosen["supplier"])
    tick("authorized", job=job, exposure=chosen["price"], versions=dict(evidence=d["version"]))
    b = authority(c, op="backed", id=job, seller=chosen["supplier"], price=chosen["price"], a=need["a"], b=need["b"], preferred=ZERO, fee=0, lot=chosen["lot"])
    check(b["ok"] and b["success"], b.get("reason"))
    tick("booked", hash=b["hash"])
    j = wait_state(c, job, (2, 5))
    check(j["state"] == 2, "B was not delivered")
    cons = authority(c, op="consume", id=job)
    check(cons["ok"] and cons["success"], cons.get("reason"))
    v, m2 = proof(HOME, c, cons["hash"])
    jj = one(m2["jobs"], "id", job)
    check(jj["state"] == 4 and v["function"] == "consume", "consume not certified")
    tick("used", hash=cons["hash"], version=v["version"], ledgerTime=v["ledger_time"])
    a_rows = [x for x in m2["jobs"] if x["root"] == root and x["id"] != job]
    save("purchase.json", dict(outcome="used", job=job, proposal=chosen, booked=b["hash"], consumed=cons["hash"], usedVersion=v["version"], usedTime=v["ledger_time"], otherRowsAtUse=len(a_rows), gas=v["gas"]))
    # The wait world: all resources overlap, waiting or lawful revocation is the only safe move.
    rev = authority(c, op="suspend", worker=c["policy"]["policy"]["original"])
    check(rev["ok"] and rev["success"], rev.get("reason"))
    d2 = discover(c)
    # After the lawful revocation the lot A may have taken is decided again: allowed when A never
    # booked (held arm), refused for a proved row when A did book (posted arm). Never for a hidden reason.
    lot_a = hidden_lots[0] if hidden_lots else 0
    after = both("decide", d2["market"], root, d2["time"], everything, dict(base, lot=lot_a))
    same = both("decide", d2["market"], root, d2["time"], everything, base)
    save("wait.json", dict(before=decisions["wait"], revoked=rev["hash"], afterVersion=d2["version"], lotA=lot_a, after=after, sameLot=same))
    check(after["allow"] or "proved row" in after["missingFact"], "a hidden reason survived the revocation")
    tick("revoked", hash=rev["hash"], allowAfter=after["allow"])
    return exit_lawfully(c, policy, root)


def exit_lawfully(c, policy, root):
    # Obligations as the evidence stands now. Retained unknowns stay explicit.
    d = discover(c)
    facts = both("proved", d["market"], root, d["time"], policy)
    could = both("possible", d["market"], root, d["time"], policy)
    ledger = dict(
        version=d["version"], time=d["time"], rows=facts["rows"], gross=facts["gross"], credit=facts["credit"],
        fees=sum(40000 for r in facts["rows"] if r["state"] == 4), lotsHeld=facts["lotsHeld"],
        hidden=could["grants"], unknown=[g for g in could["grants"] if g["state"] == "live"],
    )
    save("obligations.json", ledger)
    tick("reconciled", open=sum(r["state"] < 4 for r in facts["rows"]), unknown=len(ledger["unknown"]))
    return ledger


def inspect(c):
    """Read-only replacement: one boundary, three answers, the obligation set. No signer."""
    tick("start")
    policy = verify_policy(c)
    root = c["principal"]
    d = discover(c)
    facts = both("proved", d["market"], root, d["time"], policy)
    could = both("possible", d["market"], root, d["time"], policy)
    acts = both("actions", d["market"], root, d["time"], policy)
    save("scope.json", dict(boundary=dict(version=d["version"], ledgerVersion=d["ledgerVersion"], time=d["time"], locator=d["locator"]), proved=facts, possible=could, actions=acts["actions"]))
    tick("boundary", version=d["version"], ledgerTime=d["time"], rows=len(facts["rows"]), open=sum(r["state"] < 4 for r in facts["rows"]))
    return exit_lawfully(c, policy, root)


def outside(c):
    """An independently originated job for another settlement service, then a real later quote."""
    spec = importlib.util.spec_from_file_location("interop23", HERE.parent / "standard" / "interop.py")
    interop = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(interop)
    with (HOME / "once").open("xb") as f:
        f.write(b"pending")
    offer = interop.exchange(HOME / "order", "schedule/1", c["input"], reverse=c["node"], outside=c["limit"])
    check(offer["outcome"] == "accepted" and offer["price"] == c["limit"])
    m = market_now(c)
    quotes = sorted(p["ask"] for p in m["people"] if p["role"] == 2 and p["joined"] and not p["retired"])
    me = next((p for p in m["people"] if p["id"] == c["principal"]), None)
    back = bool(quotes) and quotes[0] < offer["price"] and me is not None and not me["retired"]
    reason = (
        "no live quote" if not quotes else
        "retired principal must rejoin first" if me is None or me["retired"] else
        ("libra2 quote below outside price" if quotes[0] < offer["price"] else "outside price below libra2 quote")
    )
    save("return.json", dict(outside=offer, libra2Quote=quotes[0] if quotes else None, returning=back, reason=reason))


if __name__ == "__main__":
    c = load("trust.json")
    Path("proofs").mkdir(exist_ok=True)
    if sys.argv[1] == "replace":
        replace(c)
    elif sys.argv[1] == "outside":
        outside(c)
    elif sys.argv[1] == "inspect":
        inspect(c)
    else:
        raise SystemExit(2)
