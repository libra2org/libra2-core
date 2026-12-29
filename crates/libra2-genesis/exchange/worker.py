"""One restricted principal per process. JSON lines over private pipes."""

import sys, json, os, time, subprocess as sp, sqlite3, fcntl
from pathlib import Path
from nacl.signing import SigningKey
from check import load, verify, digest, initial, replay
from check import certificate
from contingency import recover, options, checked
from policies import plan
from plant import Queue
from check import owner, FACTS

assert __debug__
d = Path.cwd()
role = sys.argv[1]
binpath = Path(os.environ["BIN"]) / "exchange"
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
    past = entry(tag, i)
    if past:
        assert past[0][:3] == [net, tag, t] and past[0][3] <= tick
        return
    row = [net, tag, t, tick]
    once("material/" + tag + "/" + str(i), [row, signed(buy, "effect", row)])


def entry(tag, i):
    return get("material/" + tag + "/" + str(i))


queue = Queue(db, role, net) if role in ("plant", "custody") else None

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
    if task == "provision":
        assert queue and state()["rev"] == 0
        queue.provision()
        return True
    if task == "history":
        history = queue.history()
        return history, signed(buy, "history", [net, role, history])
    if task == "queue":
        actions, rows, seq = req[1:]
        assert (
            queue and seq in (1, 2) and 1 <= len(actions) <= 7 and 1 <= len(rows) <= 16
        )
        b = state()
        out = []
        for action in actions:
            if not db.in_transaction:
                db.execute("BEGIN IMMEDIATE")
            batch = []
            for t in rows:
                job = find_job(b, t)
                p = job["permits"][seq - 1]
                supplier = p[3]
                assert p[0] and not job["incident"]
                queue.rotate(supplier, b["generation"][supplier])
                if action in ("admit", "deliver", "start", "effect"):
                    assert job["phase"] in (
                        ("primary", "unknown_B")
                        if seq == 1
                        else ("backup", "unknown_C")
                    )
                    assert (
                        not b["revoked"][supplier] and p[1] == b["generation"][supplier]
                    )
                    assert p[2] <= b["tick"] < t[5] + (3 if seq == 1 else 5)
                if action == "fence":
                    assert b["tick"] >= t[5] + (3 if seq == 1 else 5)
                if action == "admit" and seq == 1:
                    effect("cut", t, p[2])
                result = queue.event(action, t, p, seq)
                if action == "effect" and not result["duplicate"]:
                    once("effect/" + str((t[0], seq)), b["tick"])
                batch.append(result)
            db.commit()
            out.append(batch)
        return out
    if task == "capacity":
        assert role in ("owner3", "owner4")
        b = state()
        t, bid = req[1:]
        job = find_job(b, t)
        floor = job["price"] - 1 if seat == 3 else 1
        slots = 2 - sum(
            (j["supplier"] == seat or (seat == 4 and j["specialist"]))
            and j["phase"] not in ("accepted", "unfinished", "uncut")
            and b["tick"] < j["terms"][5] + 5
            for j in b["jobs"]
        )
        mode = (
            "advertise"
            if bid is None
            else ("refuse" if bid <= 0 else ("counter" if bid != floor else "accept"))
        )
        if not slots or b["revoked"][seat] or b["tick"] >= t[5] + 5:
            mode = "refuse"
        msg = [
            net,
            b["rev"],
            seat,
            t,
            time.time_ns() // 1000 + 90000000,
            mode,
            floor,
            slots,
        ]
        save("advert/" + str((b["rev"], bid)), msg)
        if mode == "accept":
            save("deal/" + str((b["rev"], t[0])), msg)
        generation = b["generation"][seat]
        active_key = (
            SigningKey(bytes.fromhex(get("replacement/" + str(generation))))
            if generation
            else buy
        )
        return [msg, signed(active_key, "capacity", msg)]
    if task == "branch":
        assert role == "replacement"
        return options(state(), *req[1:])
    if task == "select":
        assert role == "owner0"
        b = state()
        picked = checked(b, *req[1:])
        if picked == "rescue":
            save("selected/" + str(b["rev"]), req[1])
        return picked
    if task == "plan":
        assert role in ("planner", "replacement")
        return plan(*req[1:6], prior=req[6])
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
        assert op in ("finish_B", "finish_C", "handoff", "rescue", "expire_cut")
        assert 1 <= len(rows) <= 16 and [t[0] for t in rows] == sorted(
            set(t[0] for t in rows)
        )
        secondary = op in ("finish_C", "expire_cut")
        seq = 1 + secondary
        names = ["verdict/" + str((t[0], seq)) for t in rows]
        if task == "read":
            facts = [get(k) for k in names]
            assert all(f and f == facts[0] for f in facts), "receipt unavailable"
            assert facts[0][0][3] == rows and (
                facts[0][0][2] == "finished-part"
            ) == op.startswith("finish"), "opposite evidence"
            for t, chain in zip(rows, facts[0][0][4], strict=True):
                status = queue.event("status", t, chain[-1], seq)
                assert (
                    status["observed"] if op.startswith("finish") else status["fenced"]
                )
            return facts[0]
        b = state()
        first = find_job(b, rows[0])["permits"][seq - 1][2]
        at = get("effect/" + str((rows[0][0], seq)))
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
            status = queue.event("status", t, job["permits"][seq - 1], seq)
            if op.startswith("finish"):
                assert (
                    status["observed"]
                    and at is not None
                    and at == get("effect/" + str((t[0], seq)))
                )
            else:
                assert (
                    status["fenced"] and not status["pending"] and not status["started"]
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
        index = "replacement/" + str(state()["generation"][seat] + 1)
        k = get(index)
        if k is None:
            k = SigningKey.generate().encode().hex()
            save(index, k)
        return SigningKey(bytes.fromhex(k)).verify_key.encode().hex()
    assert task == "consent" and role not in ("replacement", "planner")
    cmd, revision, provider = req[1:]
    b = state()
    dep, end, epochs, tick, op, rows, extra, base = cmd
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
    required = replay(
        b,
        [cmd, [], next(i for i in range(3) if not b["revoked"][i])],
        now,
        net,
        preview=True,
    )
    active = {"plant": 3, "consumer": 6, "issuer": 7, "clock": 8, "custody": 9}
    ids = (
        [owner(seat), [999, 4, 5, 11, 13][seat]]
        if role.startswith("owner")
        else [active[role]]
    )
    mine = sorted(set(required) & set(ids))
    assert mine, "no delegation"
    if role.startswith("owner"):
        assert not b["revoked"][seat]
        if b["generation"][seat]:
            buy = SigningKey(bytes.fromhex(get("replacement/" + str(epochs[seat]))))
        if op == "rotate":
            assert extra.startswith(str(seat) + "/")
            nxt = SigningKey(bytes.fromhex(get("replacement/" + str(epochs[seat] + 1))))
            assert extra.split("/")[1] == nxt.verify_key.encode().hex()
            return [signed(buy, "intent", cmd), signed(nxt, "intent", cmd)]
        if op == "rescue":
            for t in rows:
                if seat:
                    deal = get("deal/" + str((base, t[0])))
                    assert deal[3] == t and deal[4] > now and deal[5] == "accept"
                else:
                    assert get("selected/" + str(base)) == t
        if op in ("swap", "reserve", "commission", "cancel", "rescue"):
            # Each owner independently checks the whole resulting calendar and
            # budget in preview above, then promises at most one offer per right.
            for t in rows:
                once("proposal/" + str((base, t[0])), [op, rows, extra])
        return [signed(buy if i == owner(seat) else work, "intent", cmd) for i in mine]
    if role == "issuer":
        assert op in ("admit", "rotate", "revoke")
    elif role == "consumer":
        assert op == "apply"
        for t in rows:
            j = find_job(b, t)
            assert j["paid"] and not j["applied"] and j["phase"] == "accepted"
            effect("use", t, tick)
    elif role == "clock":
        assert op in ("unknown_B", "unknown_C", "tick")
        if op == "tick":
            once("clock/" + str(tick), tick + int(extra))
    else:
        assert queue
        if op in FACTS:
            fact, sig = handle(["read", op, rows])
            assert fact == certificate(b, op, rows, json.loads(extra), active[role])
        else:
            assert op in ("cut", "commission", "expire_uncut")
    return [signed(buy, "intent", cmd)]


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
        a = time.perf_counter_ns()
        request = json.loads(line)
        b0 = time.perf_counter_ns()
        with db:
            resp = handle(request)
            c0 = time.perf_counter_ns()
        c1 = time.perf_counter_ns()
        data = json.dumps([True, resp], separators=(",", ":"))
        with open("profile.jsonl", "a") as log:
            print(
                json.dumps(
                    [request[0], b0 - a, c0 - b0, c1 - c0, time.perf_counter_ns() - c1]
                ),
                file=log,
            )
        print(data, flush=True)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        print(json.dumps([False, str(exc)[:380] or type(exc).__name__]), flush=True)
