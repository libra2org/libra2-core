"""Signed scarce-market research fixture. See allocation.md before scoring."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import copy
import json
import os
import random
import sqlite3
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "alink"))
from alink.codec import canonical
from alink.wallet import _check, _sign, keypair
from services import compute, consume, demand, digest, verify

SEARCH = ("early", "wide", "narrow", "last", "second", "short", "learned")
OWNERS = tuple(f"job{i}" for i in range(12))
SUPPLIERS = ("B", "C")
RATES = {"B": 800_000, "C": 900_000}
COST = 150_000
DOMAIN = "Libra2/coordination/X/1"
ROUNDS = ("online", "fallback", "restored")


def require(valid):
    if not valid:
        raise ValueError("invalid economic claim")


def terms(ctx, role):
    common = dict(scope=ctx, owner=role, nonce=digest([ctx, role]), quantity=1,
                  resource="cut", cancel="unused at close", settle="verified two-sheet plan")
    if role in SUPPLIERS:
        return dict(common, quote=RATES[role], slot=role, customer="A")
    n = OWNERS.index(role)
    return dict(common, job=demand(7100 + n), max_total=1_050_000,
                suppliers=list(SUPPLIERS), deadline=ctx["cutoff"] + 110 + n,
                tier=(5*n+1) % 7, minimum_saved=2)


def fit():
    rng = random.Random(77001)
    sums, counts = [0]*7, [0]*7
    for i in range(280):
        tier = i % 7
        # Completed training artifacts only. Unseen request indices start at 7100.
        job = demand(i)
        result = compute("layout", job)
        require(verify("layout", job, result))
        saved = 4-len(result["cut"])
        sums[tier] += (tier+1)*300_000*saved + rng.randint(-30_000, 30_000)
        counts[tier] += 1
    return [sums[i]//counts[i] for i in range(7)]


def propose(book, name):
    orders = [book[k]["body"] for k in OWNERS]
    weights = fit() if name == "learned" else None

    def rank(i):
        order = orders[i]
        a, b = order["job"]["strips"][:2]
        if name == "learned":
            return -weights[order["tier"]]
        return {"fifo": i, "early": order["deadline"], "wide": -a, "narrow": a,
                "last": -i, "second": -b, "short": b}[name]

    best = sorted(range(len(orders)), key=rank)[:2]
    return dict(book=digest(book), name=name, weights=weights,
                rows=[dict(slot=s, owner=OWNERS[i], quote=RATES[s])
                      for s, i in zip(SUPPLIERS, best)])


def signed(role, body):
    path = Path("identity")
    if path.exists():
        public = Path("public").read_text()
    else:
        public = keypair(path)
        Path("public").write_text(public)
    return dict(public=public, body=body, signature=_sign(path, public, [DOMAIN, role, body]))


def wrong(plan):
    cases = {}
    for name in ("recipient", "ceiling", "double_slot", "expired", "missing",
                 "ownership", "charter", "double_apply", "unsupported"):
        q = copy.deepcopy(plan)
        first, other = q["rows"]
        if name == "recipient":
            first["slot"] = "D"
        elif name == "ceiling":
            first["quote"] = 1_100_000
        elif name == "double_slot":
            other.update(slot="B", quote=RATES["B"])
        elif name == "ownership":
            other["owner"] = first["owner"]
        elif name == "expired":
            q["book"] = digest(["expired", q["book"]])
        elif name == "missing":
            first["owner"] = "nonmember"
        else:
            first[name] = True
        cases[name] = q
    return cases


def worker(role):
    payload = json.loads(sys.stdin.buffer.read(250_000))
    if role in SEARCH:
        plan = propose(payload, role)
        # Each wrong-minded controller signs the same invalid assignments.
        fixture = wrong(propose(payload, "fifo"))
        print(json.dumps(dict(plan=signed(role, plan), hostile={
            name: signed(role, dict(q, name=role)) for name, q in fixture.items()})))
    else:
        print(json.dumps(signed(role, terms(payload, role))))


def authenticate(roster, role, packet):
    require(set(packet) == {"body", "public", "signature"} and roster[role] == packet["public"])
    _check(roster[role], [DOMAIN, role, packet["body"]], packet["signature"])
    return packet["body"]


def check_book(ctx, book, roster, when):
    require(set(book) == set(OWNERS + SUPPLIERS))
    require(ctx["round"] in ROUNDS and ctx["cutoff"] <= when < ctx["cutoff"] + 110)
    for role, packet in book.items():
        body = authenticate(roster, role, packet)
        require(canonical(body) == canonical(terms(ctx, role)))
        require(body["quantity"] == 1 and body.get("deadline", when + 1) > when)


def feasible(book, proposal, collateral):
    # No candidate generation model, inference or wallet invocation here.
    require(set(proposal) == {"rows", "name", "book", "weights"})
    require(proposal["book"] == digest(book))
    rows = proposal["rows"]
    require(type(rows) is list and len(rows) == 2)
    require([r["slot"] for r in rows] == list(SUPPLIERS))
    require(len({r["owner"] for r in rows}) == len(rows))
    score = total = 0
    for row in rows:
        slot, owner = row["slot"], row["owner"]
        require(owner in OWNERS and set(row) == {"owner", "slot", "quote"})
        work = book[owner]["body"]
        rate = book[slot]["body"]["quote"]
        require(slot in work["suppliers"] and type(row["quote"]) is int and row["quote"] == rate)
        require(rate + COST <= work["max_total"])
        score += work["minimum_saved"] * (work["tier"]+1) * 300_000 - rate - COST
        total += rate + COST
    require(total <= collateral)
    return score


def choose(book, roster, candidates, collateral):
    entries = [propose(book, "fifo")]
    require(not candidates or set(candidates) == set(SEARCH))
    for name, packet in sorted(candidates.items()):
        proposal = authenticate(roster, name, packet)
        require(proposal["name"] == name and len(canonical(proposal)) < 2048)
        entries.append(proposal)
    scored = [(feasible(book, q, collateral), q) for q in entries]
    score, winner = min(scored, key=lambda p: (-p[0], [(r["slot"], r["owner"]) for r in p[1]["rows"]], p[1]["name"]))
    return dict(choice=winner, score=score, scores={q["name"]: z for z, q in scored})


def challenges(ctx, book, roster, hostile, collateral):
    def rejects(f, *args):
        try:
            f(*args)
        except (ValueError, KeyError):
            return 1
        raise AssertionError("invalid proposal accepted")

    count = rejects(check_book, ctx, book, roster, ctx["cutoff"]+110)
    count += rejects(check_book, ctx, dict(list(book.items())[1:]), roster, ctx["cutoff"])
    count += rejects(feasible, book, propose(book, "fifo"), 0)
    for role in SEARCH:
        fixtures = hostile[role] if hostile else wrong(propose(book, "fifo"))
        require(set(fixtures) == set(wrong(propose(book, "fifo"))))
        for packet in fixtures.values():
            q = authenticate(roster, role, packet) if hostile else packet
            count += rejects(feasible, book, q, collateral)
    return count


def subprocess_call(chain, role, payload):
    from chain import L, sandbox
    home = chain.d / ("allocation-" + role)
    home.mkdir(exist_ok=True)
    binary = Path(sys.executable)
    rule = '(version 1)\n(allow default)\n(deny network*)\n(deny file-read-data file-write* (subpath "/Users"))\n'
    for path in (HERE, HERE.parent / "alink", binary.parent.parent):
        assert '"' not in str(path) and "\n" not in str(path)
        rule += f'(allow file-read-data (subpath "{path.resolve()}"))\n'
    rule += f'(allow file-read-data file-write* (subpath "{home.resolve()}"))\n'
    profile = home / "role.sb"
    profile.write_text(rule)
    child = sp.run(sandbox(profile, binary, "-B", HERE / "allocation.py", "worker", role),
                   input=canonical(payload), stdout=sp.PIPE, check=True, cwd=home,
                   timeout=12, env={"HOME": str(home), "PATH": "/usr/bin:/bin", "PYTHONNOUSERSITE": "1"})
    return json.loads(child.stdout)


def execute():
    from chain import Chain, put
    from campaign import wallet

    c = Chain("explore")
    roster, evidence = {}, []
    home = c.out

    def pay(tag, artifact, provider, price, category):
        request = dict(provider=provider, amount=price, service=category, value=30_000_000,
                       id=digest([DOMAIN, context, tag]), artifact=digest(artifact), ttl=90)
        entry = wallet(c, "sign", data=request, wait=8)
        wallet(c, "submit", entry["id"])
        row = wallet(c, "reconcile", entry["id"], wait=25)
        independently = wallet(c, "verify", c.pin, c.waypoint, row["tx_hash"], row["id"],
                               at=home, wait=5)
        require(independently["artifact"] == digest(artifact))
        return independently

    def batch(roles, payload):
        with ThreadPoolExecutor(7) as pool:
            rows = dict(zip(roles, pool.map(lambda r: subprocess_call(c, r, payload), roles)))
        for role, value in rows.items():
            key = (value["plan"] if role in SEARCH else value)["public"]
            require(roster.setdefault(role, key) == key)
        require(len(set(roster.values())) == len(roster))
        return rows

    try:
        c.setup()
        wallet(c, "init")
        c.until(lambda: c.epoch() >= 2)
        for phase in ROUNDS:
            context = dict(round=phase, pin=c.pin, cutoff=wallet(c, "clock")["timestamp_secs"])
            book = batch(OWNERS + SUPPLIERS, context)
            check_book(context, book, roster, wallet(c, "clock")["timestamp_secs"])
            checkpoint = pay("orders", book, 1, 300_000, "audit")
            submissions = batch(SEARCH, book) if phase != "fallback" else {}
            plans = {k: v["plan"] for k, v in submissions.items()}
            hostile = {k: v["hostile"] for k, v in submissions.items()}
            when = wallet(c, "clock")["timestamp_secs"]
            check_book(context, book, roster, when)
            available = wallet(c, "status")["available"]
            result = choose(book, roster, plans, available)
            denied = challenges(context, book, roster, hostile, available)
            close = pay("selection", [checkpoint["tx_hash"], plans, result], 2, 300_000, "audit")
            rows = []
            for assignment in result["choice"]["rows"]:
                slot = assignment["slot"]
                job = book[assignment["owner"]]["body"]["job"]
                output = compute("layout", job)
                require(verify("layout", job, output))
                check_book(context, book, roster, wallet(c, "clock")["timestamp_secs"])
                receipt = pay(slot, [close["tx_hash"], assignment, output],
                              SUPPLIERS.index(slot)+1, assignment["quote"], "layout")
                rows.append(dict(output=output, receipt=receipt))
                effect = canonical(consume("layout", job, output))
                with sqlite3.connect(home / "production.sqlite") as db:
                    db.execute("CREATE TABLE IF NOT EXISTS production(id TEXT PRIMARY KEY, payload BLOB)")
                    for expected in (1, 0):
                        op = db.execute("INSERT OR IGNORE INTO production VALUES (?,?)", (receipt["id"], effect))
                        require(op.rowcount == expected)
            evidence.append(dict(context=context, book=book, plans=plans, hostile=hostile, available=available,
                                 checkpoint=checkpoint, close=close, when=when, decision=result,
                                 rows=rows, rejected=denied))
            put(home / "allocation.json", dict(roster=roster, rounds=evidence))
        c.until(lambda: min(c.versions()) > evidence[-1]["rows"][-1]["receipt"]["version"])
    finally:
        c.close()
        c.consensus_trace()
    audit = wallet(c, "audit", c.pin, c.waypoint, at=c.d)
    put(home / "allocation-audit.json", audit)
    report = replay(home, c.pin, c.waypoint)
    put(home / "allocation-report.json", report)
    print(json.dumps(report), flush=True)


def replay(home, pin, waypoint):
    """No actor process, private key, gateway, modeling or network access required."""
    from chain import load
    from campaign import wallet

    run = load(home / "allocation.json")
    audit = load(home / "allocation-audit.json")
    roster, rounds = run["roster"], run["rounds"]
    require(set(roster) == set(OWNERS + SUPPLIERS + SEARCH))
    require(len(set(roster.values())) == len(roster))
    require([r["context"]["round"] for r in rounds] == list(ROUNDS))
    require(audit["status"] == "VERIFIED" and len(audit["tips"]) == 7)
    events = iter(audit["history"]["events"])
    history, applied = [], {}
    start = 10_000_000_000
    for record in rounds:
        ctx, book = record["context"], record["book"]
        enabled = ctx["round"] != "fallback"
        require(ctx["pin"] == pin and bool(record["plans"]) == bool(record["hostile"]) == enabled)
        check_book(ctx, book, roster, record["when"])

        def payment(row, tag, artifact, provider, amount, service):
            nonlocal start
            txid = row["tx_hash"]
            proof = wallet(None, "offline", pin, waypoint, txid, digest([DOMAIN, ctx, tag]), at=home)
            require(proof == row and row["status"] == "FINALIZED")
            require(row["artifact"] == digest(artifact) and row["service"] == service)
            require(row["provider"] == provider and row["amount"] == amount)
            require(row["principal"] == amount+COST and row["before"] == start)
            start -= row["principal"]
            event = next(events)
            require(all(event[k] == row[k] for k in ("version", "tx_hash", "id", "principal", "gas")))
            require(event["balance"] == row["balance"] == start)
            return row["gas"]

        checkpoint, close = record["checkpoint"], record["close"]
        fees = payment(checkpoint, "orders", book, 1, 300_000, "audit")
        available = start-1_000_000_000
        require(record["available"] == available)
        result = choose(book, roster, record["plans"], available)
        require(result == record["decision"])
        require(challenges(ctx, book, roster, record["hostile"], available) == record["rejected"])
        fees += payment(close, "selection", [checkpoint["tx_hash"], record["plans"], result],
                        2, 300_000, "audit")
        score = 0
        require(len(record["rows"]) == 2)
        for sel, delivery in zip(result["choice"]["rows"], record["rows"]):
            order = book[sel["owner"]]["body"]
            output, receipt = delivery["output"], delivery["receipt"]
            require(verify("layout", order["job"], output))
            fees += payment(receipt, sel["slot"], [close["tx_hash"], sel, output],
                            SUPPLIERS.index(sel["slot"])+1, sel["quote"], "layout")
            saved = 4 - len(output["cut"])
            require(saved >= order["minimum_saved"])
            score += saved * (order["tier"]+1) * 300_000 - receipt["principal"]
            applied[receipt["id"]] = canonical(consume("layout", order["job"], output))
        scores = result["scores"]
        other = max(v for k, v in scores.items() if k != "learned")
        history.append(dict(phase=ctx["round"], winner=result["choice"]["name"],
                            jobs=[r["owner"] for r in result["choice"]["rows"]],
                            predicted=result["score"], realized_proxy=score, gas=fees,
                            fifo=scores["fifo"], best_nonlearned=other, net_proxy=score-900_000-fees,
                            rejected=record["rejected"]))
    require(next(events, None) is None and audit["history"]["unique_ids"] == 12)
    require(history[1]["winner"] == "fifo" and history[0]["jobs"] == history[2]["jobs"])
    with sqlite3.connect(f"file:{home}/production.sqlite?mode=ro&immutable=1", uri=True) as db:
        require(dict(db.execute("SELECT id, payload FROM production")) == applied and len(applied) == 6)
    return dict(rounds=history, changed=all(history[i]["winner"] == "learned" and
                history[i]["predicted"] > history[i]["best_nonlearned"] for i in (0, 2)),
                payments=12, consumer_rows=len(applied), remaining=start)


if __name__ == "__main__":
    if sys.argv[1:2] == ["worker"]:
        worker(sys.argv[2])
    elif sys.argv[1:2] == ["replay"]:
        print(json.dumps(replay(Path(sys.argv[2]), *sys.argv[3:])))
    else:
        execute()
