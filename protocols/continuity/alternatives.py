"""Matched private claims in separate books. No fungibility with native balances."""

import hashlib, json, os, sqlite3, sys, time, subprocess as sp, secrets
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from roles import check, cost, tariff, PRIMES, CLIENTS, demand, sample
from study22 import R, HERE, sha, put


def encode(x):
    return json.dumps(x, separators=(",", ":"), ensure_ascii=True)


def validate(line, op, terms, keys):
    raw, sig = line.split()
    m = json.loads(raw)
    raster = (
        ("01" * int(terms[5]) + "02" * int(terms[6]))
        if op in ("deliver", "accept")
        else ""
    )
    check(m == ["AL22", op, *terms, raster] and encode(m) == raw)
    actor = m[4] if op in ("accept", "reserve") else m[5]
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(keys[actor])).verify(
        bytes.fromhex(sig), raw.encode()
    )
    return m


def transition(book, command, keys):
    terms, proofs = command
    pin, route, buyer, seller, lot, a, b, p = terms
    check(
        pin == keys["domain"]
        and route in ("central", "replicated", "direct")
        and int(a) + int(b) <= 92
        and 0 <= int(lot) < 6
    )
    check(buyer in CLIENTS and seller in PRIMES and 240000 <= int(p) <= 900000)
    slot = buyer + lot
    if slot not in book["pending"]:
        check(slot not in book["pending"] and slot not in book["paid"])
        for msg, op in zip(proofs, ("quote", "reserve"), strict=True):
            validate(msg, op, terms, keys)
        check(
            book["gross"][buyer] + int(p) <= 1000000
            and sum(book["gross"].values()) + int(p) <= 3000000
        )
        book["gross"][buyer] += int(p)
        book["pending"][slot] = terms
    else:
        check(book["pending"].get(slot) == terms)
        for msg, op in zip(
            proofs,
            ("deliver",) if route == "replicated" else ("deliver", "accept"),
            strict=True,
        ):
            validate(msg, op, terms, keys)
        book["paid"][slot] = book["pending"].pop(slot)
        book["credits"][seller] += int(p)
    check(
        sum(book["gross"].values())
        == sum(book["credits"].values())
        + sum(int(t[-1]) for t in book["pending"].values())
    )


def empty():
    return dict(
        gross=dict.fromkeys(CLIENTS, 0),
        credits=dict.fromkeys(PRIMES, 0),
        pending={},
        paid={},
    )


def replica(name):
    keys = json.loads(Path("anchors.json").read_bytes())
    db = sqlite3.connect(name + ".db")
    db.execute("pragma synchronous=FULL")
    db.execute("create table if not exists votes(slot integer primary key, entry text)")
    log = [
        json.loads(row[0])
        for row in db.execute("select entry from votes order by slot")
    ]
    b = empty()
    for item in log:
        transition(b, item, keys)
    for line in sys.stdin:
        idx, cmd = json.loads(line)
        if idx == len(log):
            transition(b, cmd, keys)
            with db:
                db.execute("insert into votes values (?,?)", (idx, encode(cmd)))
            log.append(cmd)
        print(
            "ok" if 0 <= idx < len(log) and log[idx] == cmd else "conflict", flush=True
        )


class Desk:
    # Crash only. One append-only stream per deployment. Replicas reject
    # conflicting writes even across submitter change. A split can stall.
    def __init__(self, d, mode):
        self.d = d
        self.mode = mode
        self.log = []
        self.peers = {}
        self.count = {"direct": 0, "central": 1, "replicated": 3}[mode]
        for i in range(self.count):
            self.start(i)

    def start(self, i):
        p = sp.Popen(
            [sys.executable, "-B", __file__, "replica", str(i)],
            cwd=self.d,
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            text=True,
        )
        self.peers[i] = p
        for idx, item in enumerate(self.log):
            check(self.vote(i, idx, item) == "ok")

    def stop(self, i):
        p = self.peers.pop(i)
        p.kill()
        p.wait(5)

    def vote(self, i, idx, item):
        p = self.peers[i]
        print(encode([idx, item]), file=p.stdin, flush=True)
        return p.stdout.readline().strip()

    def commit(self, item):
        idx = len(self.log)
        if not self.count:
            with (self.d / "bilateral.ndjson").open("a") as f:
                print(encode(item), file=f)
                f.flush()
                os.fsync(f.fileno())
        else:
            votes = sum(self.vote(i, idx, item) == "ok" for i in self.peers)
            check(votes > self.count // 2)
        self.log.append(item)

    def close(self):
        for i in list(self.peers):
            self.stop(i)


def local(g):
    a, b = g["a"], g["b"]
    check(a >= 10 and b >= 10 and a + b <= 92)
    blank = bytearray(100)
    blank[: a + 2] = b"\1" * (a + 2)
    blank[a + 3 : a + b + 7] = b"\2" * (b + 4)
    raster = blank[:a] + blank[a + 3 : a + 3 + b]
    check(raster.count(1) == a and raster.count(2) == b)
    return raster.hex()


def peer(proc, op, terms, keys):
    print(encode(["AL22", op, *terms, ""]), file=proc.stdin, flush=True)
    line = proc.stdout.readline().strip()
    validate(line, op, terms, keys)
    return line


def execute(d, exe, mode, seed, disappear=False):
    d.mkdir()
    keys = {"domain": secrets.token_hex(32)}
    ps = {}
    desk = None
    market = empty()
    out = []
    try:
        prices = {n: sum(tariff(2, cost(seed, n))) for n in PRIMES}
        if mode != "local":
            for name in CLIENTS + PRIMES:
                p = sp.Popen(
                    [exe, name, keys["domain"], str(prices.get(name, 0))],
                    cwd=d,
                    text=True,
                    stdin=sp.PIPE,
                    stdout=sp.PIPE,
                )
                keys[name] = p.stdout.readline().strip()
                check(len(keys[name]) == 64)
                ps[name] = p
            put(d / "anchors.json", keys)
            desk = Desk(d, mode)
        for shift in range(6):
            for buyer in CLIENTS:
                g = demand(seed, shift, buyer)
                start = time.monotonic_ns()
                quotes = []
                if desk:
                    for seller in PRIMES[: 3 if shift else 2]:
                        terms = [
                            keys["domain"],
                            mode,
                            buyer,
                            seller,
                            str(shift),
                            str(g["a"]),
                            str(g["b"]),
                            str(prices[seller]),
                        ]
                        quote = peer(ps[seller], "quote", terms, keys)
                        quotes.append((prices[seller], seller, terms, quote))
                price, seller, terms, quote = min(
                    quotes, default=(10**7, None, None, None)
                )
                value = g["value"]
                spend = 0
                use = None
                action = "decline"
                if (
                    price + 20000 <= min(value, g["local"])
                    and market["gross"][buyer] + price <= 1000000
                ):
                    opening = [terms, [quote, peer(ps[buyer], "reserve", terms, keys)]]
                    desk.commit(opening)
                    transition(market, opening, keys)
                    action = mode
                    spend = price + 20000
                    if mode == "replicated" and len(desk.log) == 1:
                        desk.stop(0)
                        check(desk.vote(1, 0, opening) == "ok")
                        check(desk.vote(2, 0, [terms, []]) == "conflict")
                    delivery = peer(ps[seller], "deliver", terms, keys)
                    if disappear:
                        ps[buyer].kill()
                        ps[buyer].wait(4)
                        if mode == "replicated":
                            desk.commit([terms, [delivery]])
                            transition(market, [terms, [delivery]], keys)
                            desk.start(0)
                            action = "settled-absent"
                        else:
                            action = "uncertain"
                    else:
                        closing = [
                            terms,
                            (
                                [delivery]
                                if mode == "replicated"
                                else [delivery, peer(ps[buyer], "accept", terms, keys)]
                            ),
                        ]
                        desk.commit(closing)
                        transition(market, closing, keys)
                        use = validate(delivery, "deliver", terms, keys)[10]
                        check(local(g) == use)
                        if mode == "replicated" and 0 not in desk.peers:
                            desk.start(0)
                elif g["local"] < value:
                    use = local(g)
                    spend = g["local"]
                    action = "local"
                elapsed = time.monotonic_ns() - start
                out.append(
                    dict(
                        customer=buyer,
                        goal=g,
                        action=action,
                        ms=elapsed / 1e6,
                        cost=spend,
                        raster=use,
                        net=(value if use and elapsed <= 140_000_000_000 else 0)
                        - spend,
                    )
                )
                if action in ("uncertain", "settled-absent"):
                    break
            if out[-1]["action"] in ("uncertain", "settled-absent"):
                break
        if disappear:
            check(market["paid"] if mode == "replicated" else market["pending"])
        put(d / "outcomes.json", dict(rows=out, book=market, mode=mode))
    finally:
        if desk:
            desk.close()
        for p in ps.values():
            if p.poll() is None:
                p.stdin.close()
                check(p.wait(5) == 0)
    inspect(d)


def inspect(d):
    data = json.loads((d / "outcomes.json").read_bytes())
    b = empty()
    if data["mode"] != "local":
        keys = json.loads((d / "anchors.json").read_bytes())
        logs = []
        if data["mode"] == "direct":
            logs.append(
                [
                    json.loads(x)
                    for x in (d / "bilateral.ndjson").read_text().splitlines()
                ]
            )
        else:
            for db in d.glob("*.db"):
                with sqlite3.connect(
                    db.as_uri() + "?mode=ro&immutable=1", uri=True
                ) as c:
                    logs.append(
                        [
                            json.loads(x[0])
                            for x in c.execute("select entry from votes order by slot")
                        ]
                    )
        check(
            len(logs) == (3 if data["mode"] == "replicated" else 1)
            and all(x == logs[0] for x in logs)
        )
        for item in logs[0]:
            transition(b, item, keys)
    check(b == data["book"])
    for row in data["rows"]:
        if row["raster"]:
            check(row["raster"] == local(row["goal"]))
    return dict(
        net=sum(x["net"] for x in data["rows"]),
        use=sum(bool(x["raster"]) for x in data["rows"]),
        n=len(data["rows"]),
        open=len(b["pending"]),
    )


if __name__ == "__main__" and sys.argv[1] == "replica":
    replica(sys.argv[2])
