"""Crash-only signed contract comparison. No chain keys, native balances or oracle."""

from common import *
import multiprocessing as mp, random, sqlite3, statistics
from nacl.signing import SigningKey, VerifyKey

R = Path(os.environ["R"])
ROSTER = ["customer", "mill", "review", "observer", "council", "replacement", "relay"]


def key_worker(ch, name):
    key = SigningKey.generate()
    ch.send(bytes(key.verify_key).hex())
    while True:
        try:
            a = ch.recv()
        except EOFError:
            return
        if a is None:
            return
        require(
            a["by"] == name
            and a["op"]
            in {
                "customer": ["reserve", "exercise", "consume", "withdraw"],
                "replacement": ["exercise", "consume", "withdraw"],
                "council": ["succeed"],
                "mill": ["book", "ready", "deliver"],
                "observer": ["challenge", "resolve", "expire"],
                "review": ["check"],
                "relay": ["settle"],
            }[name]
        )
        ch.send(key.sign(bytes.fromhex(digest(a))).signature.hex())


def start():
    return dict(
        free=80000000,
        seller=0,
        escrow=0,
        customer="customer",
        order={},
        slots={},
        bars=80,
        cut=0,
        paid=0,
        liabilities=240000,
    )


def transition(s, a):
    name, op, i = a["by"], a["op"], str(a["id"])
    r = s["order"].get(i, {})
    state = r.get("stage", "empty")

    def move(role, old, new):
        require(name == role and state in old.split())
        r["stage"] = new

    def release():
        require(s["slots"].pop(r["lane"]) == i)

    if op == "reserve":
        move(s["customer"], "empty", "reserved")
        require(220000 <= a["price"] <= 650000 and 0 <= a["fee"] <= 50000)
        total = a["price"] + a["fee"]
        require(s["free"] >= 3200000 + total)
        s["free"] -= total
        s["escrow"] += total
        r.update(
            price=a["price"], fee=a["fee"], until=a["clock"] + 24, terms=a["terms"]
        )
        s["order"][i] = r
    elif op == "book":
        move("mill", "reserved", "booked")
        k = str(a["lane"])
        require(
            k not in s["slots"]
            and 0 <= a["lane"] < 5
            and s["bars"] > 0
            and a["terms"] == r["terms"]
        )
        s["slots"][k] = i
        r["lane"] = k
        s["bars"] -= 1
    elif op == "ready":
        move("mill", "booked", "available")
    elif op == "succeed":
        require(name == "council" and s["customer"] == "customer" and s["escrow"])
        s["customer"] = "replacement"
    elif op == "exercise":
        move(s["customer"], "available", "binding")
        require(a["clock"] <= r["until"])
    elif op in ("withdraw", "expire"):
        move("observer" if op == "expire" else s["customer"], "available", "cancelled")
        require((a["clock"] > r["until"]) == (op == "expire"))
        s["seller"] += r["fee"]
        s["free"] += r["price"]
        s["escrow"] -= r["price"] + r["fee"]
        release()
        s["bars"] += 1
    elif op == "deliver":
        move("mill", "binding", "delivered")
        require(a["artifact"] == digest([i, r["terms"], 100 - 40 - 1]))
        r["artifact"] = a["artifact"]
        s["cut"] += 1
    elif op in ("check", "challenge", "resolve", "consume"):
        role, old, new = {
            "check": ("review", "delivered", "checked"),
            "challenge": ("observer", "checked", "held"),
            "resolve": ("observer", "held", "checked"),
            "consume": (s["customer"], "checked", "consumed"),
        }[op]
        move(role, old, new)
        require(a["artifact"] == r["artifact"])
    elif op == "settle":
        move("relay", "consumed", "paid")
        s["escrow"] -= r["price"] + r["fee"]
        s["seller"] += r["price"] + r["fee"]
        s["paid"] += 1
        release()
    else:
        raise ValueError(op)
    require(
        s["free"] >= 3200000
        and s["escrow"] >= 0
        and s["free"] + s["escrow"] + s["seller"] == 80000000
    )
    require(
        s["bars"]
        + s["cut"]
        + sum(
            x["stage"] in ("booked", "available", "binding")
            for x in s["order"].values()
        )
        == 80
    )
    return s


def apply(state, raw, keys, pin, seq, prev):
    a, sig = raw
    require(a["pin"] == pin and a["seq"] == seq and a["prev"] == prev and seq <= 2000)
    VerifyKey(bytes.fromhex(keys[a["by"]])).verify(
        bytes.fromhex(digest(a)), bytes.fromhex(sig)
    )
    return transition(json.loads(json.dumps(state)), a)


def store(ch, path, keys, pin):
    db = sqlite3.connect(path)
    db.execute("pragma synchronous=FULL")
    db.execute(
        "CREATE TABLE IF NOT EXISTS log(n INTEGER PRIMARY KEY, raw TEXT NOT NULL)"
    )
    state = start()
    prev = pin
    n = 0
    for n, data in db.execute("select n,raw from log order by n"):
        raw = json.loads(data)
        state = apply(state, raw, keys, pin, n, prev)
        prev = digest(raw)
    ch.send([n, prev])
    while True:
        raw = ch.recv()
        if raw is None:
            break
        try:
            i = raw[0]["seq"]
            if i <= n:
                require(
                    json.loads(
                        db.execute("select raw from log where n=?", (i,)).fetchone()[0]
                    )
                    == list(raw)
                )
            else:
                new = apply(state, raw, keys, pin, n + 1, prev)
                with db:
                    db.execute("insert into log values(?,?)", (i, json.dumps(raw)))
                state = new
                n = i
                prev = digest(raw)
            ch.send([n, prev, digest(state)])
        except Exception as e:
            ch.send(type(e).__name__)
    db.close()


class Service:
    def __init__(self, d, replicas):
        self.d = d
        d.mkdir()
        self.rep = replicas
        self.procs = []
        self.nodes = {}
        self.keys = {}
        self.apps = {}
        self.pin = os.urandom(32).hex()
        self.prev = self.pin
        self.state = start()
        self.log = []
        self.count = 0
        for role in ROSTER:
            pipe, _ = self.spawn(key_worker, role)
            self.apps[role] = pipe
            self.keys[role] = pipe.recv()
        for n in range(replicas):
            self.open(n)

    def spawn(self, f, *args):
        a, b = mp.Pipe()
        p = mp.Process(target=f, args=(b, *args), daemon=True)
        p.start()
        b.close()
        self.procs.append((a, p))
        return a, p

    def open(self, n):
        pipe, p = self.spawn(store, self.d / (str(n) + ".sqlite"), self.keys, self.pin)
        self.nodes[n] = pipe, p
        seq, previous = pipe.recv()
        require(previous == (digest(self.log[seq - 1]) if seq else self.pin))
        for raw in self.log[seq:]:
            pipe.send(raw)
            require(pipe.recv()[1] == digest(raw))

    def crash(self, n):
        pipe, p = self.nodes.pop(n)
        p.kill()
        p.join()
        pipe.close()

    def submit(self, raw, reject=False):
        require(not self.rep or len(self.nodes) > self.rep // 2)
        for ch, _ in self.nodes.values():
            ch.send(raw)
        responses = [ch.recv() for ch, _ in self.nodes.values()]
        if reject:
            require(all(isinstance(x, str) for x in responses))
            try:
                apply(
                    self.state, raw, self.keys, self.pin, len(self.log) + 1, self.prev
                )
            except Exception:
                self.count += 1
                return
            raise AssertionError("unauthorized effect")
        if self.log and self.log[-1] == raw:
            require(
                all(
                    x == [len(self.log), self.prev, digest(self.state)]
                    for x in responses
                )
            )
            return
        new = apply(self.state, raw, self.keys, self.pin, len(self.log) + 1, self.prev)
        self.prev = digest(raw)
        self.log.append(raw)
        require(all(x == [len(self.log), self.prev, digest(new)] for x in responses))
        self.state = new

    def call(
        self, who, op, i, price=360000, fee=20000, lane=0, reject=False, late=False
    ):
        terms = digest([i, price, fee])
        ch = self.apps[who]
        a = dict(
            pin=self.pin,
            prev=self.prev,
            seq=len(self.log) + 1,
            clock=len(self.log) + (30 if late else 0),
            op=op,
            by=who,
            id=i,
            terms=terms,
            lane=lane,
            price=price,
            fee=fee,
            artifact=digest([str(i), terms, 59]),
        )
        ch.send(a)
        raw = [a, ch.recv()]
        self.submit(raw, reject)
        return raw

    def stop(self):
        for pipe, p in self.procs:
            if p.is_alive():
                pipe.send(None)
                p.join(5)
                if p.is_alive():
                    p.kill()
                    p.join()
            pipe.close()

    def audit(self):
        state = start()
        prev = self.pin
        for j, raw in enumerate(self.log):
            state = apply(state, raw, self.keys, self.pin, j + 1, prev)
            prev = digest(raw)
        require(state == self.state and state["escrow"] == 0 and not state["slots"])
        save(
            self.d / "public.json",
            dict(log=self.log, keys=self.keys, pin=self.pin, final=state),
        )
        return dict(events=len(self.log), rejected=self.count, final=state, head=prev)


def trial(root, rep):
    x = Service(root, rep)
    run = x.call
    try:
        start_ns = time.monotonic_ns()
        run("customer", "reserve", 0)
        run("mill", "book", 0)
        run("mill", "ready", 0)
        run("customer", "reserve", 1)
        run("mill", "book", 1, reject=True)
        run("mill", "book", 1, lane=1)
        run("mill", "ready", 1)
        run("observer", "expire", 1, reject=True)
        run("council", "succeed", 0)
        run("customer", "exercise", 0, reject=True)
        recovery = None
        if rep:
            x.crash(0)
        if rep == 1:
            t = time.monotonic_ns()
            x.open(0)
            recovery = time.monotonic_ns() - t
        run("replacement", "exercise", 0)
        run("replacement", "exercise", 0, reject=True)
        run("mill", "deliver", 0)
        if rep == 3:
            t = time.monotonic_ns()
            x.open(0)
            recovery = time.monotonic_ns() - t
        run("review", "check", 0)
        run("observer", "challenge", 0)
        run("replacement", "consume", 0, reject=True)
        run("relay", "settle", 0, reject=True)
        run("observer", "resolve", 0)
        run("replacement", "consume", 0)
        raw = run("relay", "settle", 0)
        x.submit(raw)
        run("relay", "settle", 0, reject=True)
        run("observer", "expire", 1, late=True)
        run("observer", "expire", 1, reject=True, late=True)
        elapsed = time.monotonic_ns() - start_ns
        if rep:
            for j in range(rep):
                x.crash(j)
                x.open(j)
        return dict(
            **x.audit(),
            ms=elapsed / 1e6,
            recoveryMs=recovery / 1e6 if recovery else None
        )
    finally:
        x.stop()


if __name__ == "__main__":
    data = {}
    for key, n in [("direct", 0), ("central", 1), ("replicated", 3)]:
        data[key] = trial(R / key, n)
        print(key, data[key]["ms"], flush=True)
    require(all(x["final"] == data["direct"]["final"] for x in data.values()))
    save(R / "replication.json", data)
