"""Paired economic estimates, native timings and crash-only receipt replay."""

from audit17 import *
import random, statistics as stats, tempfile, sqlite3


def perf(data):
    def compare(ds):
        by = [[], []]
        for a in ds:
            for i in range(1, 6):
                pair = sorted(
                    [x for x in a["orders"] if x["pair"] == i], key=lambda x: x["batch"]
                )
                require(len(pair) == 2 and [x["batch"] for x in pair] == [False, True])
                x, y = pair
                require(
                    x["n"] == y["n"]
                    and x["price"] == y["price"]
                    and x["graph"]["need"] == y["graph"]["need"]
                    and x["artifact"]["schedule"] == y["artifact"]["schedule"]
                    and x["supplier"] == y["supplier"]
                )
                for j, o in enumerate(pair):
                    require(o["releases"] == (1 if j else o["n"]))
                    by[j].append(o)

        def measures(waves):
            return dict(
                medianGas=median(w["gas"] / w["n"] for w in waves),
                p95ms=p95([w["latency"] for w in waves]),
                perSecond=1000
                * sum(w["n"] for w in waves)
                / sum(w["latency"] for w in waves),
                releaseWaitMs=median(w["wait"] for w in waves),
                gas=sum(w["gas"] for w in waves),
                transactions=sum(w["tx"] for w in waves),
                n=sum(w["n"] for w in waves),
            )

        a, b = map(measures, by)
        return dict(
            individual=a,
            batch=b,
            changes=[
                100 * (b[k] / a[k] - 1) * (1 if k == "perSecond" else -1)
                for k in ["medianGas", "p95ms", "perSecond"]
            ],
        )

    result = compare(data)
    rng = random.Random(17173)
    from itertools import product

    samples = {
        q: compare([data[i] for i in q])["changes"] for q in product(range(3), repeat=3)
    }
    boot = [samples[tuple(rng.randrange(3) for i in range(3))] for _ in range(10000)]
    result["intervals"] = [[sorted(col)[j] for j in (249, 9749)] for col in zip(*boot)]
    return result


def replay(a):
    # Measure crash-only commit persistence separately. No assertion of equal trust.
    begin = time.perf_counter()
    cpu = time.process_time()
    payload = 0
    with tempfile.TemporaryDirectory() as tmp:
        paths = [Path(tmp) / str(i) for i in range(3)]
        db = [sqlite3.connect(p) for p in paths]
        for b in db:
            b.execute("pragma synchronous=FULL")
            b.execute(
                "create table receipts(v integer primary key,h text unique,entry blob)"
            )

        def commit(b, row):
            with b:
                b.execute("insert into receipts values(?,?,?)", row)

        rows = []
        for i, x in enumerate(a["ledger"]):
            line = json.dumps(x, sort_keys=True).encode()
            row = (x["v"], x["h"], line)
            rows.append(row)
            if i == len(a["ledger"]) // 2:
                db[0].close()
            for b in db if i < len(a["ledger"]) // 2 else db[1:]:
                commit(b, row)
                payload += len(line)
        start = time.perf_counter()
        db[0] = sqlite3.connect(paths[0])
        for row in db[1].execute(
            "select * from receipts order by v limit -1 offset ?", (len(rows) // 2,)
        ):
            commit(db[0], row)
        recovery = time.perf_counter() - start
        for b in db:
            require(b.execute("select * from receipts order by v").fetchall() == rows)
            try:
                commit(b, rows[-1])
                raise ValueError("duplicate accepted")
            except sqlite3.IntegrityError:
                pass
            b.close()
        return dict(
            ms=1000 * (time.perf_counter() - begin),
            cpu=time.process_time() - cpu,
            copyBytes=payload,
            storage=sum(p.stat().st_size for p in paths),
            recoverMs=recovery * 1000,
            entries=len(rows),
        )


def interval(xs):
    m = stats.mean(xs)
    e = 2.81 * stats.stdev(xs) / math.sqrt(len(xs))
    return dict(
        mean=round(m, 3),
        low=round(m - e, 3),
        high=round(m + e, 3),
        p05=sorted(xs)[len(xs) // 20],
    )


def study(seed, n, fees):
    p = sp.Popen(
        [Path(os.environ["V"]) / "sim17", str(seed), str(n), *map(str, fees)],
        stdout=sp.PIPE,
    )
    cols = [[] for _ in range(10)]
    sums = [[0] * 16 for _ in range(7)]
    regimes = [[0] * 7 for _ in range(20)]
    for i in range(n):
        z = [list(map(int, p.stdout.readline().split())) for _ in range(11)]
        require(z[10] == z[3] and all(len(t) == 16 for t in z))
        val = [t[0] for t in z]
        for j in range(7):
            regimes[i % 20][j] += val[j]
            for k, y in enumerate(z[j]):
                sums[j][k] += y
        for out, y in zip(
            cols,
            [
                val[1] - val[0],
                val[5] - val[2],
                val[5] - val[3],
                val[5] - val[4],
                val[6] - val[5],
                val[6] - val[2],
                z[5][3],
                val[1] - val[7],
                val[1] - val[8],
                val[5] - val[9],
            ],
        ):
            out.append(y)
    require(p.wait() == 0)
    return dict(
        n=n,
        contrasts=list(map(interval, cols)),
        means=[[v / n for v in a] for a in sums],
        regimes=[[v * 20 / n for v in a] for a in regimes],
    )


def data():
    return [load(d / "audit.json") for d in runs()]


def main():
    seen = data()
    require(len(seen) == 3)
    performance = perf(seen)
    registered = load(HERE / "prereg.json")
    reps = list(map(replay, seen))
    # Coefficients price incremental CPU, signed payload and retained bytes only.
    rep = max(
        1,
        round(
            stats.mean(
                100 * x["cpu"] + 10 * (x["copyBytes"] + x["storage"]) / 1048576
                for x in reps
            )
            / 64
        ),
    )
    prices = [0, 2, 5, rep] + [
        max(1, round(performance[j]["gas"] / performance[j]["n"] / 1000))
        for j in ["individual", "batch"]
    ]
    estimates = dict(
        prereg=registered,
        performance=performance,
        replication=reps,
        prices=prices,
        columns="surplus customer institution minimumOperator completed bars work locked refused failed interrupted exits renewed enforcementCost attempted hhi1000".split(),
    )
    for k, n in [("development", 100), ("calibration", 500), ("heldout", 10000)]:
        estimates[k] = study(registered["streams"][k], n, prices)
    # Equal-cost control allows the same infrastructure shock and specialization.
    estimates["equal"] = study(17003, 10000, prices[:3] + [prices[5]] + prices[4:])[
        "contrasts"
    ][2]
    require(estimates["equal"]["mean"] == 0 and estimates["equal"]["p05"] == 0)
    save(R / "economics.json", estimates)
    print(performance, prices, estimates["heldout"]["contrasts"])


if __name__ == "__main__":
    main()
