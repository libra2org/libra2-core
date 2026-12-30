"""Crash-only witness log. Single fenced writer, durable 2 of 3, signed independent commands."""

from common import *
import sqlite3, tempfile, socket, resource, statistics
from nacl.signing import SigningKey, VerifyKey


def data(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":")).encode()


def apply(rows, packet, keys):
    p, sig = packet
    VerifyKey(bytes.fromhex(keys[p["actor"]])).verify(data(p), bytes.fromhex(sig))
    if p["index"] < len(rows):
        require(rows[p["index"]] == packet)
        return "duplicate"
    require(
        p["index"] == len(rows)
        and p["previous"] == (digest(rows[-1]) if rows else "genesis")
    )
    n, g = divmod(p["index"], 9)
    require(n < 4 and p["cycle"] == n)
    client = ROLES[1 + n % 3]
    machine = ROLES[4 + min(n, 2)]
    provider = "sponsor" if n == 0 else "west"
    tag, who = [
        ("order", client),
        ("reserve", "director"),
        ("cut", machine),
        ("replace" if n == 1 else "probe", "director"),
        ("deliver", machine),
        ("review", provider),
        ("challenge", "challenger"),
        ("consume", client),
        ("settle", "rescue"),
    ][g]
    require(p["actor"] == who and p["op"] == tag)
    require(
        600000 <= p["price"] <= 1200000
        and 100000 <= p["cost"] <= 300000
        and 50000 <= p["fee"] <= 180000
        and p["cost"] + p["fee"] + 100000 < p["price"]
    )
    if g:
        require(all(p[k] == rows[-1][0][k] for k in ("price", "cost", "fee", "job")))
    if g >= 4:
        a, b, c = p["job"]
        require(p["result"] == min(max(a, b + c), max(b, a + c), max(c, a + b)))
    rows.append(packet)
    return "applied"


def accounts(rows):
    cash = 4000000
    escrow = demand = spent = paid = used = 0
    for p, _ in rows:
        op = p["op"]
        if op == "order":
            demand = p["price"]
        if op == "reserve":
            escrow = p["cost"] + p["fee"]
            cash -= escrow
            require(cash >= 3200000)
        if op == "cut":
            used += 1
        if op == "settle":
            paid += demand
            spent += escrow
            cash += demand
            demand = escrow = 0
    require(cash + escrow == 4000000 + paid - spent)
    return dict(
        cash=cash, demand=demand, escrow=escrow, spent=spent, paid=paid, used=used
    )


def replica():
    keys = json.loads(input())
    db = sqlite3.connect("replica.db")
    db.execute("pragma synchronous=FULL")
    db.execute("create table if not exists log(id integer primary key, packet blob)")
    rows = []
    for (b,) in db.execute("select packet from log order by id"):
        apply(rows, json.loads(b), keys)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen(8)
        print(s.getsockname()[1], flush=True)
        while True:
            conn, _ = s.accept()
            with conn:
                conn.settimeout(3)
                q = json.loads(conn.makefile("rb").readline(16384))
                if q == "read":
                    out = rows
                elif q == "stats":
                    out = [
                        accounts(rows),
                        time.process_time(),
                        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        Path("replica.db").stat().st_size,
                    ]
                else:
                    try:
                        out = apply(rows, q, keys)
                        if out == "applied":
                            accounts(rows)
                            with db:
                                db.execute(
                                    "insert into log values (?,?)", (len(rows), data(q))
                                )
                    except (ValueError, KeyError):
                        out = "rejected"
                conn.sendall(data(out) + b"\n")


def signer():
    name = sys.argv[2]
    key = SigningKey.generate()
    print(bytes(key.verify_key).hex(), flush=True)
    for line in sys.stdin:
        p = json.loads(line)
        require(p["actor"] == name and p["index"] < 36)
        print(key.sign(data(p)).signature.hex(), flush=True)


def experiment(root):
    children = []
    clients = {}
    servers = {}
    traffic = 0
    keys = {}
    lat = []
    order = []
    restart = 0

    def spawn(*args):
        cwd = root / args[-1]
        cwd.mkdir(exist_ok=True)
        p = sp.Popen(
            [sys.executable, "-B", __file__, *args],
            cwd=cwd,
            text=True,
            stdin=sp.PIPE,
            stdout=sp.PIPE,
        )
        children.append(p)
        return p

    def send(p, x):
        p.stdin.write(data(x).decode() + "\n")
        p.stdin.flush()
        return p.stdout.readline().strip()

    def query(i, q):
        nonlocal traffic
        with socket.create_connection(("127.0.0.1", servers[i][1]), timeout=4) as s:
            req = data(q) + b"\n"
            s.sendall(req)
            raw = s.makefile("rb").readline(131072)
            traffic += len(req) + len(raw)
            return json.loads(raw)

    def launch(i):
        proc = spawn("replica", str(i))
        servers[i] = (proc, int(send(proc, keys)))

    cpu = time.process_time()
    try:
        for n in ROLES[:9] + ROLES[17:]:
            clients[n] = p = spawn("signer", n)
            keys[n] = p.stdout.readline().strip()
        for i in range(3):
            launch(i)
        rows = []
        for n in range(4):
            start = time.monotonic()
            client = ROLES[1 + n % 3]
            machine = ROLES[4 + min(n, 2)]
            v = 1 + n % 3
            a, b, c = 36 + v * 2 + n, 15 + v, 20 + n
            for g, (op, actor) in enumerate(
                [
                    ("order", client),
                    ("reserve", "director"),
                    ("cut", machine),
                    ("replace" if n == 1 else "probe", "director"),
                    ("deliver", machine),
                    ("review", "west" if n else "sponsor"),
                    ("challenge", "challenger"),
                    ("consume", client),
                    ("settle", "rescue"),
                ]
            ):
                if n == 1 and g == 3:
                    t = time.monotonic()
                    servers[0][0].kill()
                    servers[0][0].wait()
                    clients["sponsor"].kill()
                    clients["sponsor"].wait()
                    rows = query(1, "read")
                    require(rows == query(2, "read"))
                    restored = []
                    for q in rows:
                        apply(restored, q, keys)
                    require(accounts(restored)["used"] == 2)
                    restart = 1000 * (time.monotonic() - t)
                tick = time.monotonic()
                p = dict(
                    index=len(rows),
                    previous=digest(rows[-1]) if rows else "genesis",
                    cycle=n,
                    op=op,
                    actor=actor,
                    price=810000 + v * 10000,
                    cost=[135000, 145000, 158000, 158000][n] + 3500 * n,
                    fee=[63000, 85500, 98000, 101500][n],
                    job=[a, b, c],
                    result=min(max(a, b + c), max(b, a + c), max(c, a + b)),
                )
                packet = [p, send(clients[actor], p)]
                voters = [1, 2] if restart else [0, 1, 2]
                require(sum(query(i, packet) == "applied" for i in voters) >= 2)
                rows.append(packet)
                if n == 1 and g == 8:
                    require(all(query(i, packet) == "duplicate" for i in voters))
                lat.append(1000 * (time.monotonic() - tick))
            order.append(1000 * (time.monotonic() - start))
        launch(0)
        lag = query(0, "read")
        for q in rows[len(lag) :]:
            require(query(0, q) == "applied")
        results = [query(i, "stats") for i in range(3)]
        require(
            all(
                query(i, "read") == rows and results[i][0] == accounts(rows)
                for i in range(3)
            )
        )
        return dict(
            rows=rows,
            keys=keys,
            final=results[0][0],
            bytes=traffic,
            latencyMs=lat,
            ordersMs=order,
            recoveryMs=restart,
            cpuSeconds=time.process_time() - cpu + sum(q[1] for q in results),
            rssBytes=sum(q[2] for q in results),
            diskBytes=sum(q[3] for q in results),
        )
    finally:
        for p in children:
            if p.poll() is None:
                p.terminate()
            p.wait()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        if sys.argv[1] == "signer":
            signer()
        else:
            replica()
    else:
        with tempfile.TemporaryDirectory() as home:
            r = experiment(Path(home))
            print(
                {k: v for k, v in r.items() if k not in ("rows", "keys", "latencyMs")}
            )
            save(Path(os.environ["R"]) / "replication.json", r)
