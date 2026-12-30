"""History-level inference. No resampling periods or assigning value to internal transfers."""

from audit16 import *
from statistics import mean, stdev


def comparison(xs):
    m = mean(xs)
    e = 2.74 * stdev(xs) / len(xs) ** 0.5
    return dict(
        delta=round(m, 2),
        lo=round(m - e, 2),
        hi=round(m + e, 2),
        p05=sorted(xs)[len(xs) // 20],
        clears=m - e > 100,
    )


def model(seed, n, rep, fee, details=False):
    process = sp.Popen(
        [Path(os.environ["V"]) / "sim16", str(seed), str(n), str(rep), str(fee)],
        stdout=sp.PIPE,
    )
    cols = [[] for i in range(6)]
    stats = [[0] * 5 for _ in range(100)]
    env = [[0] * 6 for i in range(16)]
    for i in range(n):
        block = [list(map(int, process.stdout.readline().split())) for _ in range(100)]
        if details:
            for j, x in enumerate(block):
                for k, y in enumerate(x):
                    stats[j][k] += y
        v = [row[0] for row in block]
        differences = [
            v[48] - v[43],
            v[48] - v[28],
            v[48] - v[38],
            v[47] - v[46],
            v[49] - v[48],
            block[48][4],
        ]
        for j, x in enumerate(differences):
            cols[j].append(x)
            env[i % 16][j] += x
    require(process.wait() == 0)
    result = dict(n=n, contrasts=list(map(comparison, cols)))
    if details:
        result.update(
            cells=[[round(x / n, 3) for x in row] for row in stats],
            byEnvironment=[[round(x / (n // 16), 2) for x in row] for row in env],
        )
    return result


def main():
    reg = load(HERE / "prereg.json")
    rep = load(R / "replication.json")
    # Scenario valuation only. 100k per CPU second, 1k/MiB peak
    # working set and 10k/MiB wire plus retained data. No exchange rate.
    units = max(
        1,
        round(
            (
                100 * rep["cpuSeconds"]
                + (rep["rssBytes"] + 10 * (rep["bytes"] + rep["diskBytes"])) / 1048576
            )
            / 4
        ),
    )
    data = [load(d / "audit.json") for d in runs()]
    require(len(data) >= 2)
    fees = round(mean(x["gas"] for q in data[1:] for x in q["orders"]) / 1000)
    result = dict(prereg=reg, replicated=units, native=fees)
    for k, n in [("development", 100), ("calibration", 500), ("evaluation", 10000)]:
        result[k] = model(reg["seeds"][k], n, units, fees, k == "evaluation")
    result["sensitivity"] = [
        model(16042, 10000, j, fees)["contrasts"][1]
        for j in [max(1, units // 2), units * 2]
    ]
    print(units, fees, result["evaluation"]["contrasts"])
    save(R / "economics.json", result)


if __name__ == "__main__":
    main()
