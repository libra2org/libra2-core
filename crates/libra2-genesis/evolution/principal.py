"""One restricted principal per process. JSON lines over private pipes."""

import sys, json, os, time, subprocess as sp, sqlite3, fcntl
from pathlib import Path
from nacl.signing import SigningKey
from account import load, digest, initial, replay
from account import ROLE
import goods


assert __debug__
d = Path.cwd()
role = sys.argv[1]
binpath = Path(os.environ["BIN"]) / "evolution"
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
    task = req[0]
    if task == "observe":
        return state()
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
    if task in ("route", "reconstruct"):
        assert role in ("planner", "replacement")
        b = state()
        if task == "reconstruct":
            return dict(
                revision=b["rev"],
                org=b["org"],
                claims=[
                    j for j in b["jobs"] if j["phase"] not in ("paid", "cancelled")
                ],
                cash=b["cash"],
                authority="proposal only",
            )
        from router import decide

        return decide(b, *req[1:])
    if task == "quote":
        assert role in ("owner2", "owner3")
        i, quantity, bid = req[1:]
        assert 1 <= quantity <= 2 and 1 <= bid <= 10
        floor = 1 if seat == 3 else 5 if quantity == 2 else 9
        value = [
            net,
            i,
            seat,
            quantity,
            bid,
            floor,
            "accept" if bid >= floor else "counter",
        ]
        if bid >= floor:
            save("offer/" + str(i), [quantity, bid])
        return [value, signed(buy, "quote", value)]
    if task == "ballot":
        assert role in ("owner2", "issuer", "clock")
        b = state()
        from router import vote

        decision = vote(b, role, req[1])
        save("vote", decision)
        return [decision, signed(buy, "ballot", [net, decision])]
    if task == "request":
        rows, limit, share = req[1:]
        assert role in ("owner0", "owner1")
        t = next(t for t in rows if t[1] == seat)
        assert 0 < limit <= 18 and t[7] <= limit and (len(rows) == 1 or share is True)
        assert not get("route/" + str(t[0]))
        spec = [net, rows, limit, share]
        once("request/" + str(t[0]), spec)
        return signed(buy, "request", spec)
    if task == "local":
        row = req[1]
        assert role in ("owner0", "owner1") and row[1] == seat
        key = str(row[0])
        once("route/" + key, ["local", row])
        if not get("used/" + key):
            art = goods.plan([row])
            use = goods.consume([row], art, seat)
            once(
                "used/" + key,
                dict(
                    row=row,
                    artifact=art,
                    use=use,
                    signature=signed(buy, "local", [net, row, use]),
                ),
            )
        return get("used/" + key)
    if task == "effect":
        t, art = req[1:]
        assert role in ("owner2", "plant", "custody", "owner0", "owner1")
        b = state()
        j = next(j for j in b["jobs"] if j["terms"] == t)
        assert j["phase"] in ("started", "delivered", "disputed") and j["permit"]
        rows = [v["terms"][:7] for v in b["jobs"] if v["terms"][8] == t[8]]
        assert digest("artifact", art).hex() == j["artifact"]
        quality = goods.verify(rows, art)
        assert quality["sheets"] == 1
        once("effect/" + str(t[8]), [j["permit"], j["artifact"]])
        if role in ("owner0", "owner1"):
            assert t[1] == seat and get("route/" + str(t[0])) == ["external", t]
            k = "used/" + str(t[0])
            if not get(k):
                use = goods.consume(rows, art, seat)
                once(
                    k,
                    dict(
                        rows=rows,
                        artifact=art,
                        use=use,
                        signature=signed(
                            buy, "used", [net, t, j["permit"], j["artifact"], use]
                        ),
                    ),
                )
            return get(k)
        return quality
    if task == "consent":
        cmd = req[1]
        b = state()
        op, rows, data = cmd[4:7]
        need = replay(b, [cmd, [], 0], time.time_ns() // 1000, net, True)
        k = next(i for i, v in ROLE.items() if v == role)
        assert k in need
        if op == "form":
            vote_record = get("vote")
            assert (
                vote_record["action"] == "form" and vote_record["revision"] == b["rev"]
            )
        if op in ("reserve", "bind"):
            a = goods.plan([t[:7] for t in rows])
            assert a["sheets"] == 1 and digest("artifact", a).hex() == data
            if k == 2:
                assert get("offer/" + str(rows[0][0])) == [
                    len(rows),
                    5 if len(rows) == 2 else 9,
                ]
            if k == 10:
                assert get("offer/" + str(rows[0][0])) == [1, 1]
            if k in (0, 1):
                t = next(t for t in rows if t[1] == k)
                record = get("request/" + str(t[0]))
                assert (
                    record[:2] == [net, rows]
                    and record[2] >= t[7]
                    and (len(rows) == 1 or record[3])
                )
                once("route/" + str(t[0]), ["external", t])
        if op in ("deliver", "pay") and k != 10:
            for t in rows:
                if k in (0, 1) and k != t[1]:
                    continue
                j = next(j for j in b["jobs"] if j["terms"] == t)
                assert get("effect/" + str(t[8])) == [j["permit"], j["artifact"]]
                if k in (0, 1):
                    assert get("used/" + str(t[0]))
        once("promise/" + str(b["rev"]), cmd)
        return signed(buy, "intent", cmd)
    raise ValueError("unknown local request")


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
