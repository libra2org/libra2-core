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
binpath = Path(os.environ["BIN"]) / "enterprise"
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
    if task == "advertise":
        assert role in ROLE.values()
        i = next(k for k, v in ROLE.items() if v == role)
        offers = {
            0: ("demand", 0),
            1: ("decomposition", 0),
            2: ("layout", 6),
            10: ("layout", 7),
            12: ("reserve", 1),
            7: ("verify", 1),
            8: ("schedule", 1),
            3: ("execution", 0),
            9: ("custody", 0),
            6: ("consume", 0),
        }
        action, ask = offers[i]
        ad = dict(
            principal=i,
            service=action,
            ask=ask,
            bond=2 if action == "layout" else 0,
            capacity=2 if action == "reserve" else 1,
            delivery="4 revisions to start",
            input="libra2/080/sheet",
            quality="deterministic geometry and schedule",
            evidence="joint journals, consumer attestation",
            new_option=3 if i == 10 else 1,
        )
        return [ad, signed(buy, "ad", [net, ad])]
    if task == "bid":
        assert role in ["owner2", "owner3"]
        b = state()
        i, offer = req[1:]
        free = all(
            j["terms"][3] != seat or j["phase"] in ("cancelled", "paid")
            for j in b["jobs"]
        )
        floor = 6
        reply = (
            "refuse"
            if not free or b["cash"][seat] < 2 or offer < 5
            else "counter" if offer < floor else "accept"
        )
        bid = [net, b["rev"], i, seat, offer, floor, reply]
        if reply == "accept":
            save("offer/" + str(i), [offer, b["rev"], b["generation"]])
        return [bid, signed(buy, "bid", bid)]
    if task == "evaluate":
        assert role in ("owner1", "issuer", "clock")
        b = state()
        orders, price, fee, risk, outside = req[1:]
        assert 0 <= orders <= 16 and 0 <= risk <= 100
        share = 2 if role == "owner1" else 1
        capital = share * 4
        # Fixed point, hundredths. Members charge their time and capital even when no orders close.
        gross = orders * (price - fee - 3) * 25 * share
        loss = orders * risk * share
        cost = capital * 6 + orders * 8 + 35
        expected = gross - cost - loss
        choice = (
            "accept"
            if expected > outside
            else ("counter" if price < 13 and orders else "refuse")
        )
        v = dict(
            role=role,
            net=net,
            revision=b["rev"],
            orders=orders,
            price=price,
            fee=fee,
            capital=capital,
            share=share,
            withdraw="residual only",
            gross=gross,
            risk=loss,
            time_and_capital=cost,
            expected=expected,
            outside=outside,
            choice=choice,
        )
        if b["phase"] == "NEGOTIATING":
            save("membership", v)
        if b["phase"] == "ACTIVE":
            save("renewal", v)
        return [v, signed(buy, "vote", v)]
    if task == "decide":
        assert role == "owner0"
        proposals, local = req[1:]
        # Preserve the direct option, including for very short relationships.
        candidates = [x for x in proposals if x["viable"] and x["quote"] <= 18]
        return (
            min(candidates, key=lambda x: (x["quote"], x["risk"]))["name"]
            if candidates and min(x["quote"] for x in candidates) < local
            else "direct"
        )
    if task in ("reconstruct", "budget"):
        assert role in ("planner", "replacement")
        b = state()
        open_jobs = [j for j in b["jobs"] if j["phase"] not in ("paid", "cancelled")]
        if task == "reconstruct":
            return dict(
                rev=b["rev"],
                charter=b["charter"],
                obligations=open_jobs,
                cash=b["cash"],
                escrow=b["escrow"],
                capability="advisory",
                action=(
                    "discover"
                    if any(j["phase"] == "reserved" for j in open_jobs)
                    else "hold"
                ),
            )
        i, p, f, k = req[1]
        cash = b["cash"][7]
        debit = f + 3
        return dict(
            action=(
                "defer"
                if debit + 4 > cash
                else "authorize" if p > debit and b["phase"] == "ACTIVE" else "refuse"
            ),
            revision=b["rev"],
            cost=debit,
            benefit=p,
            available=cash,
            reserve=4,
            authority="A B F G supplier and standby",
            uncertainty="payment latency",
            alternatives=["smaller scope", "defer"],
            expiration=b["rev"] + 1,
        )
    if task == "produce":
        t, value = req[1:]
        b = state()
        job = next(j for j in b["jobs"] if j["terms"] == t)
        assert job["phase"] in ("started", "unknown")
        i = t[0]
        spec = goods.request(i)
        if role == "owner1":
            return spec
        if role in ("owner2", "owner3"):
            assert seat == t[3] and value == spec
            return goods.layout(spec)
        if role == "owner0":
            return goods.optimize(spec, value)
        if role == "clock":
            value = goods.schedule(spec, value)
        attestation = goods.verify(spec, value)
        h = goods.digest(value)
        once("artifact/" + str(i), [job["permit"], h])
        if role == "clock":
            return value
        if role == "consumer":
            key = "application/" + str(i)
            if not get(key):
                use = goods.consume(spec, value)
                once(
                    key, [use, signed(buy, "consumed", [net, i, job["permit"], h, use])]
                )
            return get(key)
        return attestation
    if task == "consent":
        cmd = req[1]
        b = state()
        op = cmd[4]
        need = replay(b, [cmd, [], 0], time.time_ns() // 1000, net, preview=True)
        principal = next(i for i, v in ROLE.items() if v == role)
        assert principal in need
        if op == "ratify" and principal in (1, 7, 8):
            assert (
                get("membership")["choice"] == "accept"
                and get("membership")["revision"] == b["rev"]
            )
        if op == "renew":
            vote = get("renewal")
            assert vote["choice"] == "accept" and vote["revision"] == b["rev"]
        if op in ("authorize", "reserve", "transfer") and principal in (2, 10):
            for t in cmd[5]:
                if t[3] == seat or op == "transfer":
                    assert get("offer/" + str(t[0])) == [
                        t[2],
                        b["rev"],
                        b["generation"],
                    ]
        if op in ("deliver", "complete") and principal in (3, 9, 6, 7, 8):
            i = cmd[5][0][0]
            j = next(j for j in b["jobs"] if j["terms"][0] == i)
            assert get("artifact/" + str(i)) == [j["permit"], cmd[6]]
            if role == "consumer":
                assert get("application/" + str(i))
        # A distinct intent cannot be substituted while waiting for finality.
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
