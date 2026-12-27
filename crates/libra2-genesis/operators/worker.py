"""One restricted principal per process. JSON lines over private pipes."""

import sys, json, os, time, subprocess as sp, sqlite3, fcntl
from pathlib import Path
from nacl.signing import SigningKey
from check import load, verify, digest, initial, replay
from allocation import quote, plan, recover

assert __debug__
d = Path.cwd()
role = sys.argv[1]
binpath = Path(os.environ["BIN"]) / "operators"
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
elif role in ("plant", "consumer", "issuer"):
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
    if task == "demand":
        assert role == "owner0"
        tick, jobs, arm = req[1:]
        once("demand/" + str(tick), [jobs, arm])
        return get("history", [0, 0, 0, 0])
    if task == "offer":
        assert role in ("owner1", "owner2")
        b = state()
        assert not b["revoked"][seat] and req[1] == b["tick"]
        if b["generation"][seat]:
            buy = SigningKey(bytes.fromhex(get("replacement")))
        tick, jobs, opportunity, arm = req[1:]
        o = quote(seat, jobs, opportunity, arm == "learn", get("sales", [0, 0]))
        msg = [net, seat, tick, o]
        once("quote/" + str(tick), o)
        return [msg, signed(buy, "offer", msg)]
    if task == "approve":
        assert role.startswith("owner")
        tick, proposed, bids = req[1:]
        approved_state = state()
        assert tick == approved_state["tick"] and not approved_state["revoked"][seat]
        assert len(bids) == 2
        for i, (msg, sig) in enumerate(bids, 1):
            assert msg[:3] == [net, i, tick]
            verify(approved_state["keys"][i], "offer", msg, sig)
        rows = proposed["terms"]
        if not seat:
            jobs, arm = get("demand/" + str(tick))
            assert proposed == plan(
                tick, jobs, [b[0][3] for b in bids], get("history", [0, 0, 0, 0]), arm
            )
        else:
            own = get("quote/" + str(tick))
            for t in rows:
                if seat == 2 and not t[9]:
                    continue
                assert any(
                    k == t[0] and v == t[4 + 2 * seat] and t[4] in lanes
                    for k, v, lanes in own
                )
        once("approved/" + str(tick), rows)
        return True
    if task == "learn":
        assert role.startswith("owner")
        b = state()
        tick = req[1]
        if get("learned/" + str(tick)):
            return True
        accepted = [j for j in b["jobs"] if j["terms"][5] == tick]
        h = get("history", [0, 0, 0, 0])
        sales = get("sales", [0, 0])
        for j in accepted:
            h[0] += 1
            if j["paid"] != 1 and not j["phase"].startswith("unknown"):
                h[1] += 1
                if j["terms"][9]:
                    h[2] += 1
                    h[3] += int(j["paid"] == 2)
        if seat:
            sales[0] += len(get("quote/" + str(tick), []))
            sales[1] += sum(1 for j in accepted if seat == 1 or j["terms"][9])
        save("history", h)
        save("sales", sales)
        save("learned/" + str(tick), True)
        return True
    if task == "permits":
        assert role == "plant"
        return [
            json.loads(r[0])
            for r in db.execute(
                "select v from journal where k like 'source/%' order by k"
            )
        ]
    if task == "receipts":
        assert role in ("plant", "consumer")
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
    if op not in ("rotate", "revoke", "open"):
        assert not extra
    if op not in ("rotate", "revoke", "open", "tick"):
        assert rows
    if role.startswith("owner"):
        assert not b["revoked"][seat], "revoked seat"
        if b["generation"][seat]:
            buy = SigningKey(bytes.fromhex(get("replacement")))
        key = buy
        if op == "open":
            assert not b["rev"] and extra in ("fixture", "live")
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
                        x["terms"][4] != lane
                        or start >= x["terms"][5] + (5 if alt and x["terms"][9] else 3)
                    )
                    for x in b["jobs"]
                ), "order or exclusive calendar conflict"
                if seat == buyer:
                    once("stock/" + str((s, v)), t)
                if seat == 1 or (seat == 2 and alt):
                    for moment in range(start, start + (3 if seat == 1 else 5)):
                        once("lane/" + str((lane, moment)), t)
            cost = sum(
                (t[6] + t[8] if t[1] == seat else 0) + (t[7] if seat == 1 else 0)
                for t in rows
            )
            assert cost <= b["cash"][seat], "budget"
        elif op == "signed_exit_B":
            assert (
                seat == 1
                and b["mode"] == "fixture"
                and all(
                    find_job(b, t)["phase"] == "primary" and t[9] and tick - t[5] < 3
                    for t in rows
                )
            )
        else:
            assert seat in (1, 2) and op == ("finish_B" if seat == 1 else "finish_C")
            for t in rows:
                assert find_job(b, t)["phase"] == (
                    "primary" if seat == 1 else "backup"
                ), "wrong finisher"
                assert tick - t[5] < (3 if seat == 1 else 5)
                assert get("lane/" + str((t[4], t[5]))) == t, "missing reservation"
                once("permit/" + str(t[0]), cmd)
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
    assert role == "plant"
    if op == "tick":
        assert not rows and tick < 512
        once("tick/" + str(tick), [dep, tick])
    else:
        for t in rows:
            k = t[0]
            phase = find_job(b, t)["phase"]
            age = tick - t[5]
            bdone = entry("B", k)
            cdone = entry("C", k)
            if op == "cut":
                assert phase == "reserved" and age < 2 and not entry("void", k)
                effect("cut", t, tick)
            elif op == "expire_uncut":
                assert phase == "reserved" and age >= 2 and not entry("cut", k)
                once("void/" + str(k), t)
            elif op in ("handoff", "signed_exit_B"):
                assert (
                    phase in ("primary", "unknown_B")
                    and not bdone
                    and not cdone
                    and entry("cut", k)
                ), "completion or custody conflict"
                if op == "signed_exit_B":
                    assert phase == "primary" and t[9] and age < 3
                    verify(b["keys"][1], "intent", cmd, provider)
                else:
                    assert age >= 3
                effect("fence", t, tick)
            elif op == "expire_cut":
                assert (
                    phase in ("backup", "unknown_C")
                    and age >= 5
                    and not cdone
                    and entry("fence", k)
                )
                once("void/" + str(k), t)
            elif op in ("finish_B", "finish_C"):
                primary = op == "finish_B"
                assert (
                    entry("cut", k)
                    and phase == ("primary" if primary else "backup")
                    and age < (3 if primary else 5)
                )
                assert bool(entry("fence", k)) != primary and not get("void/" + str(k))
                assert not (cdone if primary else bdone)
                assert not b["revoked"][1 if primary else 2]
                verify(b["keys"][4 if primary else 5], "intent", cmd, provider)
                effect(op[-1], t, tick)
                once("source/" + str(k), [cmd, provider])
            elif op in ("unknown_B", "unknown_C"):
                assert phase == ("primary" if op[-1] == "B" else "backup")
            elif op in ("confirm_B", "confirm_C"):
                assert (
                    phase == "unknown_" + op[-1]
                    and entry(op[-1], k)
                    and get("source/" + str(k))
                ), "no evidence"
            else:
                raise ValueError("not a plant operation")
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
