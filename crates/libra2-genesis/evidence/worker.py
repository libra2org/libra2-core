"""One restricted principal per process. JSON lines over private pipes."""

import sys, json, os, time, subprocess as sp, sqlite3, fcntl
from pathlib import Path
from nacl.signing import SigningKey
from check import load, verify, digest, initial, replay
from check import certificate
from allocation import plan, quote, recover, learn

assert __debug__
d = Path.cwd()
role = sys.argv[1]
binpath = Path(os.environ["BIN"]) / "evidence"
lock = open("worker.lock", "a")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
cfg = load(d / "deployment.json")
net = load(d / "pin.json")
assert digest("deployment", cfg["anchor"]).hex() == net
native = cfg["anchor"]["chain"] == 4
db = sqlite3.connect("owner.sqlite")
db.execute("pragma synchronous=FULL")
db.execute("create table if not exists journal(k text primary key,v text)")


def get(k, default=None):
    row = db.execute("select v from journal where k=?", (k,)).fetchone()
    return json.loads(row[0]) if row else default


def save(k, v):
    db.execute("insert or replace into journal values(?,?)", (k, json.dumps(v)))


def once(k, v):
    old = get(k)
    if old is not None:
        assert old == v, "conflicting durable intent"
    else:
        save(k, v)


def run(mode):
    p = sp.run([binpath, mode, d], capture_output=True, timeout=24)
    if p.returncode:
        raise ValueError(p.stderr.decode()[-356:])
    return p.stdout.splitlines()[-1].decode()


def state():
    if native:
        b, now, _ = json.loads(run("watch"))
        assert not b["rev"] or b["deployment"] == net
        assert b["rev"] >= get("last", 0), "stale snapshot"
        save("last", b["rev"])
        return b
    return get("book", initial(cfg))


def signed(key, tag, v):
    return key.sign(digest(tag, v)).signature.hex()


def effect(tag, t, tick):
    i = t[0]
    row = [net, tag, t, tick]
    once("material/" + tag + "/" + str(i), [row, signed(buy, "effect", row)])


def entry(tag, i):
    return get("material/" + tag + "/" + str(i))


def valid_plan(b, rows):
    if b["mode"] == "fixture":
        return
    exact = get("approved/" + str(b["tick"]))
    assert exact is not None and rows == exact, "unapproved terms"


if role.startswith("owner"):
    seat = int(role[-1])
    keys = (d / "keys").read_bytes()
    buy = SigningKey(keys[:32])
    work = SigningKey(keys[64:96])
elif role in ("plant", "consumer", "issuer", "custody", "clock"):
    buy = SigningKey((d / "keys").read_bytes()[:32])
elif role.startswith("replica"):
    buy = SigningKey((d / "keys").read_bytes()[:32])


def handle(req):
    global buy
    task = req[0]
    if task == "observe":
        return state()
    if task == "recover":
        assert role == "replacement"
        b = state()
        # Ignore a stale untrusted suggestion even when addressed to this worker.
        return [b["rev"], recover(b)]
    if task == "plan":
        assert role in ("planner", "replacement")
        return plan(*req[1:])
    if task == "commit":
        assert not native
        pkt, now, expected = req[1:]
        b = get("book", initial(cfg))
        if b["rev"] == expected["rev"]:
            assert b == expected and get("packet/" + str(b["rev"])) == pkt
        else:
            b = replay(b, pkt, now, net)
            assert b == expected
            save("book", b)
            save("packet/" + str(b["rev"]), pkt)
        return (
            signed(buy, "replica", [net, b["rev"], pkt])
            if role.startswith("replica")
            else True
        )
    if task == "submit":
        assert native and role.startswith("owner") and req[1][2] == seat
        pkt, rev = req[1:]
        assert pkt[0][0] == net
        p = d / f"tx-{rev}.json"
        once("outbox/" + str(rev), pkt)
        (d / "proposal.json").write_text(json.dumps(pkt))
        if not p.exists():
            try:
                run("submit")
            except ValueError:
                if not p.exists():
                    raise
                relay(rev)
        else:
            relay(rev)
        return load(p)
    if task == "relay":
        assert role.startswith("owner")
        relay(req[1])
        return True
    if task == "decision":
        assert role == "replacement"
        step, attempt, reply, credits = req[1:]
        assert 0 <= attempt < 12 and credits >= 0
        if reply == "verified":
            return "settle"
        if reply == "conflict":
            return "isolate"
        if credits < 1:
            return "wait"
        return ["receipt", "observe", "fence", "wait"][step]
    if task == "demand":
        assert role == "owner0"
        tick, jobs, arm = req[1:]
        once("demand/" + str(tick), [jobs, arm])
        return get("history", [])
    if task == "offer":
        assert role in ("owner1", "owner2", "owner3")
        tick, jobs, cost, calendar = req[1:]
        b = state()
        assert tick == b["tick"] and not b["revoked"][seat]
        msg = [net, seat, tick, quote(seat, jobs, cost, calendar)]
        once("quote/" + str(tick), msg)
        return [msg, signed(buy, "offer", msg)]
    if task == "approve":
        assert role.startswith("owner")
        tick, proposed, bids = req[1:]
        b = state()
        assert tick == b["tick"] and not b["revoked"][seat]
        assert sorted(x[0][1] for x in bids) == [1, 2, 3]
        for msg, sig in bids:
            assert msg[0] == net and msg[2] == tick
            verify(b["keys"][10 if msg[1] == 3 else msg[1]], "offer", msg, sig)
        if not seat:
            jobs, arm = get("demand/" + str(tick))
            assert proposed == plan(
                tick, jobs, [x[0] for x in bids], get("history", []), arm, b["cash"]
            )
        else:
            if seat > 1:
                assert (
                    sum(t[9] > 0 and 2 + t[4] // 16 == seat for t in proposed["terms"])
                    <= 4
                )
            own = get("quote/" + str(tick))
            assert own in [x[0] for x in bids]
            for t in proposed["terms"]:
                if seat > 1 and (not t[9] or seat != 2 + t[4] // 16):
                    continue
                assert [
                    t[0],
                    t[4] % 16,
                    t[6] if seat == 1 else t[8],
                    0 if seat == 1 else t[9],
                ] in own[3]
        once("approved/" + str(tick), proposed["terms"])
        return True
    if task == "learn":
        assert role == "owner0"
        b = state()
        h = learn(b)
        save("history", h)
        return h
    if task == "journal":
        return [
            json.loads(r[0])
            for r in db.execute(
                "select v from journal where k like 'batch/%' order by k"
            )
        ]
    if task in ("read", "record"):
        assert role in ("plant", "custody")
        op, rows = req[1:]
        secondary = op in ("finish_C", "expire_cut")
        seq = 1 + secondary
        names = ["verdict/" + str((t[0], seq)) for t in rows]
        if task == "read":
            facts = [get(k) for k in names]
            assert all(f and f == facts[0] for f in facts), "receipt unavailable"
            assert facts[0][0][3] == rows and (
                facts[0][0][2] == "finished-part"
            ) == op.startswith("finish"), "opposite evidence"
            return facts[0]
        b = state()
        first = find_job(b, rows[0])["permits"][seq - 1][2]
        at = b["tick"]
        if not op.startswith("finish"):
            at = rows[0][5] + (5 if secondary else 3)
        for t in rows:
            job = find_job(b, t)
            assert entry("cut", t[0]) and not job["incident"]
            assert job["phase"] in (
                ("backup", "unknown_C") if secondary else ("primary", "unknown_B")
            )
            if secondary:
                assert get("verdict/" + str((t[0], 1)))[0][2] == "drained-fence"
            if op.startswith("finish"):
                i = 2 + t[4] // 16 if secondary else 1
                assert (
                    not b["revoked"][i]
                    and b["generation"][i] == job["permits"][seq - 1][1]
                )
            # In this synchronous plant there is no external queue. A lost local
            # cut/permit boundary or a buffered request disables the fence.
            assert get("boundary/" + str((t[0], seq))) == t and not get(
                "pending/" + str(t[0])
            )
        fact = certificate(
            b, op, rows, [first, at, 0, seq], 3 if role == "plant" else 9
        )
        result = [fact, signed(buy, "journal", fact)]
        for name in names:
            once(name, result)
        once("batch/" + names[0], result)
        return result
    if task == "receipts":
        assert role in ("plant", "consumer", "custody")
        return [
            json.loads(r[0])
            for r in db.execute(
                "select v from journal where k like 'material/%' order by k"
            )
        ]
    if task == "new":
        assert role.startswith("owner")
        k = get("replacement")
        if k is None:
            k = SigningKey.generate().encode().hex()
            save("replacement", k)
        return SigningKey(bytes.fromhex(k)).verify_key.encode().hex()
    assert task == "consent" and role not in ("replacement", "planner")
    cmd, revision, provider = req[1:]
    b = state()
    dep, end, epochs, tick, op, rows, extra = cmd
    assert (
        dep == net
        and tick == b["tick"]
        and revision == b["rev"]
        and epochs == b["generation"]
    ), "stale proof"
    now = time.time_ns() // 1000
    assert len(rows) <= 16 and now < end <= now + 120000000
    assert [row[0] for row in rows] == sorted(set(row[0] for row in rows))
    assert all(
        len(row) == 10 and all(type(v) == int and 0 <= v <= 65535 for v in row)
        for row in rows
    )
    if op not in ("rotate", "revoke", "open", "tick"):
        assert rows
    if role.startswith("owner"):
        assert not b["revoked"][seat], "revoked seat"
        if b["generation"][seat]:
            buy = SigningKey(bytes.fromhex(get("replacement")))
        key = buy
        if op == "open":
            assert (
                not b["rev"]
                and extra.split("/")[0] in ("fixture", "live")
                and digest("admission", json.loads(extra.split("/", 1)[1])).hex()
                == b["admission"]
            )
        elif op == "rotate":
            assert extra.startswith(str(seat) + "/")
            nxt = SigningKey(bytes.fromhex(get("replacement")))
            assert extra.split("/")[1] == nxt.verify_key.encode().hex()
            return [signed(buy, "intent", cmd), signed(nxt, "intent", cmd)]
        elif op == "reserve":
            valid_plan(b, rows)
            for t in rows:
                idx, buyer, s, v, lane, start, price, bond, premium, alt = t
                assert (
                    s < 32
                    and v == b["version"][s]
                    and start == tick
                    and buyer in (0, 2)
                ), "invalid owner or stock generation"
                assert price <= 12 and bond <= 6 and premium <= 3 and alt <= price
                assert (buyer == 0 and s < 31) or (
                    buyer == 2 and s == 31 and not alt
                ), "stock owner"
                if b["mode"] == "fixture":
                    assert t[6:] == ([12, 6, 1, 9] if not buyer else [12, 6, 0, 0])
                assert all(
                    x["terms"][0] != idx
                    and (
                        x["terms"][4] % 16 != lane % 16
                        or start >= x["terms"][5] + (5 if alt and x["terms"][9] else 3)
                    )
                    for x in b["jobs"]
                ), "order or exclusive calendar conflict"
                if seat == buyer:
                    once("stock/" + str((s, v)), t)
                if seat == 1 or (seat == 2 + lane // 16 and alt):
                    for moment in range(start, start + (3 if seat == 1 else 5)):
                        once("lane/" + str((lane % 16, moment)), t)
            cost = sum(
                (t[6] + t[8] if t[1] == seat else 0) + (t[7] if seat == 1 else 0)
                for t in rows
            )
            assert cost <= b["cash"][seat], "budget"
        else:
            assert (op == "cut" and seat == 1) or (op == "handoff" and seat in (2, 3))
            for t in rows:
                if seat > 1 and (not t[9] or 2 + t[4] // 16 != seat):
                    continue
                assert find_job(b, t)["phase"] in (
                    ["reserved"] if seat == 1 else ["primary", "unknown_B"]
                )
                assert tick - t[5] < (2 if seat == 1 else 5)
                assert get("lane/" + str((t[4] % 16, t[5]))) == t
                once("permit/" + str(t[0]), [epochs, t, tick])
            key = work
        return signed(key, "intent", cmd)
    if role == "issuer":
        assert op in ("rotate", "revoke") and b["mode"] == "fixture"
        return signed(buy, "intent", cmd)
    if role == "consumer":
        assert op == "apply"
        for t in rows:
            j = find_job(b, t)
            assert (
                j["paid"] and not j["applied"] and j["phase"] == "accepted"
            ), "unavailable or consumed"
            effect("use", t, tick)
        return signed(buy, "intent", cmd)
    if role == "clock":
        if op == "tick":
            assert not rows and 1 <= int(extra) <= 3
            once("clock/" + str(tick), tick + int(extra))
        else:
            assert op in ("unknown_B", "unknown_C")
            for t in rows:
                assert find_job(b, t)["phase"] == (
                    "primary" if op == "unknown_B" else "backup"
                )
    else:
        assert role in ("plant", "custody")
        for t in rows:
            k = t[0]
            j = find_job(b, t)
            assert not j["incident"]
            if op == "cut":
                assert (
                    j["phase"] == "reserved"
                    and tick - t[5] < 2
                    and not entry("void", k)
                )
                effect("cut", t, tick)
                once("boundary/" + str((k, 1)), t)
            elif op == "expire_uncut":
                assert (
                    j["phase"] == "reserved"
                    and tick - t[5] >= 2
                    and not entry("cut", k)
                )
                effect("void", t, tick)
            else:
                fact, sig = handle(["read", op, rows])
                assert fact == certificate(
                    b, op, rows, json.loads(extra), 3 if role == "plant" else 9
                )
                assert j["phase"] in (
                    ["primary", "unknown_B"]
                    if op in ("finish_B", "handoff")
                    else ["backup", "unknown_C"]
                )
                if op == "handoff" and t[9] and tick - t[5] < 5:
                    once("boundary/" + str((k, 2)), t)
    return signed(buy, "intent", cmd)


def find_job(b, t):
    return next(j for j in b["jobs"] if j["terms"] == t)


def relay(rev):
    import urllib.request, urllib.error

    assert cfg["api"].startswith("127.0.0.1:")
    tx = (d / f"signed-{rev}.bcs").read_bytes()
    req = urllib.request.Request(
        "http://" + cfg["api"] + "/v1/transactions",
        data=tx,
        headers={"Content-Type": "application/x.libra2.signed_transaction+bcs"},
    )
    try:
        urllib.request.urlopen(req, timeout=3).close()
    except urllib.error.HTTPError as e:
        if e.code not in (400, 409):
            raise


for line in sys.stdin:
    try:
        with db:
            resp = handle(json.loads(line))
        print(json.dumps([True, resp], separators=(",", ":")), flush=True)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        print(json.dumps([False, str(exc)[:380] or type(exc).__name__]), flush=True)
