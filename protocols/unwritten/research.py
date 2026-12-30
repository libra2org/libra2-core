"""Paired history inference. No transfer to a customer creates spendable revenue for the firm."""

from audit15 import *
from statistics import stdev
import math

names = "surplus buyer supplier verifier retained losses locks insolvent used refused recovery survived waste capital standby shocks postRecovery utility stock shadow".split()


def rounded(x):
    return round(x, 4)


def contrast(xs, ys):
    d = [x - y for x, y in zip(xs, ys, strict=True)]
    ref = mean(ys)
    effect = abs(ref) * 0.0077
    mid = mean(d)
    sd = stdev(d)
    span = 3 * sd / math.sqrt(len(d))
    tails = sorted(d)
    return dict(
        delta=rounded(mid),
        low=rounded(mid - span),
        high=rounded(mid + span),
        control=rounded(ref),
        threshold=rounded(effect),
        superior=mid - span > effect,
        required=math.ceil((3.842 * sd / effect) ** 2) if effect else None,
        p01=tails[len(d) // 100],
        p99=tails[-1 - len(d) // 100],
    )


def study(seed, n, gas):
    path = R / f"paired-{seed}.txt"
    with path.open("wb") as out:
        sp.run(
            [Path(os.environ["V"]) / "sim", str(seed), str(n), str(gas)],
            stdout=out,
            check=True,
        )
    totals = [[[0] * 20 for a in range(36)] for e in range(10)]
    columns = [[] for _ in range(18)]
    with path.open() as stream:
        for i, line in enumerate(stream):
            row = list(map(int, line.split()))
            require(len(row) == 729)
            arms = [row[j : j + 20] for j in range(0, 720, 20)]
            for a, stats in enumerate(arms):
                t = totals[i % 10][a]
                for k, v in enumerate(stats):
                    t[k] += v

            def avg(start, width, stride, col=0):
                return sum(
                    arms[g + j][col]
                    for g in range(start, 36, stride)
                    for j in range(width)
                ) / (36 // stride * width)

            b = [avg(3 * j, 3, 9) for j in range(3)]
            without = [avg(3 * j, 3, 9, 19) for j in range(3)]
            z = [
                b[2],
                b[1],
                avg(27, 9, 36),
                avg(18, 9, 36),
                avg(2, 1, 3),
                avg(1, 1, 3),
                b[1] - b[0],
                without[1] - without[0],
                *row[720:],
                avg(0, 1, 3),
            ]
            for col, v in zip(columns, z):
                col.append(v)
    require(i + 1 == n)
    results = {
        key: contrast(columns[j * 2], columns[j * 2 + 1])
        for j, key in enumerate(["identity", "ledger", "adaptive", "interaction"])
    }
    results["standby"] = contrast(columns[4], columns[-1])
    results["adaptiveFixed"] = contrast(columns[5], columns[-1])
    cells = [
        [dict(zip(names, [rounded(q * 10 / n) for q in a])) for a in t] for t in totals
    ]
    sensitivity = [rounded(mean(c)) for c in columns[8:-1]]
    return dict(
        seed=seed,
        n=n,
        contrasts=results,
        cells=cells,
        lossFromMissing=dict(
            zip(
                [
                    "charter",
                    "finance",
                    "operations",
                    "commerce",
                    "verification",
                    "experience",
                ],
                sensitivity[:6],
            )
        ),
        nativeCostSensitivity=sensitivity[6:],
    )


def research():
    audit = load(R / "audit.json")[0]
    marginal = [
        t["gas"]
        for t in audit["txs"]
        if t["function"]
        in (
            "accept",
            "review",
            "consume",
            "resolve",
            "begin",
            "deliver",
            "settle",
            "demand",
        )
        and t["success"]
    ]
    gas = round(sum(marginal) / 3000)
    development = study(15001, 100, gas)
    calibration = study(15002, 500, gas)
    save(R / "calibration.json", dict(development=development, calibration=calibration))
    test = study(15003, 10000, gas)
    for name, x in test["contrasts"].items():
        x["calibrationN"] = calibration["contrasts"][name]["required"]
    test.update(
        gas=gas,
        unit="1000 test octas per 100 periods",
        parity="identical cost and capability replay checked for each native arm",
        environments=[
            "Stable",
            "Founder loss",
            "Coordinator outage",
            "Supplier failure",
            "Verifier shortage",
            "Repeated loss",
            "Demand collapse",
            "Novel order",
            "Correlated outage",
            "Thin margins",
        ],
    )
    for row in test["cells"]:
        for n, a in enumerate(row):
            base = row[n - n % 3]
            extra = a["standby"] - base["standby"]
            avoided = a["surplus"] - base["surplus"] + extra
            a["breakEvenEvents"] = (
                rounded(extra * a["shocks"] / avoided)
                if avoided > 0 and a["shocks"] > 0 and extra > 0
                else None
            )
    save(R / "economics.json", test)
    print(gas, test["contrasts"])


if __name__ == "__main__":
    research()
