"""Paired Monte Carlo. Integer utility is separate from native LBT."""

import json, os, random, statistics as stats
from pathlib import Path
from collections import defaultdict

ARMS = "ABCDEFGHI"
SCENARIOS = "stable intermittent verification competition scarcity supplier founder delayed parallel turnover margins collapse recovery".split()


def traces(seed, n):
    rng = random.Random(seed)
    for k in range(n):
        case = SCENARIOS[k % len(SCENARIOS)]
        rows = []
        for t in range(24):
            demand = (
                0
                if case == "collapse" and t >= 10
                else int(rng.random() < (0.4 if case == "intermittent" else 0.9))
            )
            if case == "parallel" and t % 3 == 0:
                demand *= 2
            cost = rng.randint(5, 15)
            value = rng.randint(25, 55)
            price = min(
                value - 2, 16 if case == "competition" else 32 - t // 2 if case == "margins" else 28
            )
            cap = rng.random() > (0.58 if case == "scarcity" else 0.12)
            offline = case == "supplier" and t >= 10 or rng.random() < 0.12
            lag = 3 if case == "delayed" and t % 2 == 0 else 1
            rows.append((demand, cost, value, price, cap, offline, lag, rng.random()))
        yield case, rows


def model(rows, case, arm, prior, signals, fee=1, overhead=1):
    money = 100
    due = defaultdict(int)
    value = work = income = verify = benefit = external = loss = refusals = lag_total = carrying = 0
    owner = arm in "FGHI"
    running = True
    cost0 = 0
    for t, (d, c, v, p, cap, off, lag, draw) in enumerate(rows):
        money += due.pop(t, 0)
        if case == "founder" and t == 10:
            if arm == "C":
                running = False
            elif arm in "DFGHI":
                penalty = 2 if arm in "DI" else 4
                value -= penalty
                loss += penalty
                money -= penalty
        if not running:
            continue
        if owner or arm == "D":
            fixed = overhead + (arm in "HI") + (case == "turnover" and t % 5 == 0)
            value -= fixed
            cost0 += fixed
            money -= fixed
        if money <= 5:
            running = False
            continue
        for _ in range(d):
            # All suppliers and retries use the same capacity shocks per order.
            check = (9 if case == "verification" else 2) * fee
            if arm == "A":
                if cap and v > c + check + 8:
                    value += v - c - check - 8
                    work += 1
                continue
            search = 4 if arm in "BE" else 1
            fallback = off or not cap
            extra = 4 if fallback else 0
            eligible = not fallback or draw > 0.36
            if case == "recovery" and t in (9, 10) and arm not in "DI":
                eligible = False
            if case == "founder" and 10 <= t < 12 and arm in "FGH":
                eligible = False
            estimate = prior if arm == "G" else 0
            if arm == "H" and signals:
                # Real model advice is reused only as a simulator input.
                signal = signals[t % len(signals)]
                if signal["valid"] and signal["choice"] == 0:
                    eligible = False
            outlay = c + check + search + extra
            if not eligible or money < outlay + 5 or p <= outlay + estimate:
                refusals += 1
                continue
            money -= outlay
            due[t + lag] += p
            value += v - outlay
            income += c
            benefit += v - p
            verify += check
            external += int(fallback)
            work += 1
            lag_total += lag
        carrying += sum(due.values())
    return (
        value,
        work,
        benefit,
        income,
        verify,
        cost0,
        loss,
        carrying,
        int(running),
        max(0, work - 1),
        lag_total,
        refusals,
        external,
        money + sum(due.values()),
    )


def run(n=10000):
    root = Path(os.environ["R"])
    src = root / "planner.json"
    signals = [x["decision"] for x in json.loads(src.read_text())["cases"]] if src.exists() else []
    train = list(traces(120041, 250))
    prior = max(
        range(5),
        key=lambda margin: sum(model(rows, c, "G", margin, signals)[0] for c, rows in train),
    )
    metrics = "net completed consumer supplier verification overhead recovery outstanding_ticks survival repeat delay refusals alternative closing".split()
    summary = {}
    for label, fee, base in [("base", 1, 1), ("costly_check", 2, 1), ("costly_charter", 1, 2)]:
        sums = {a: [0] * len(metrics) for a in ARMS}
        values = defaultdict(list)
        strata = defaultdict(lambda: defaultdict(list))
        for case, rows in traces(120083, n):
            d = max(1, sum(r[0] for r in rows))
            for a in ARMS:
                outcomes = model(rows, case, a, prior, signals, fee, base)
                sums[a] = [old + x for old, x in zip(sums[a], outcomes)]
                values[a].append(outcomes[0] / d)
                strata[case][a].append(outcomes[0] / d)
        arms = {
            a: dict(zip(metrics, [v / n for v in row]))
            | dict(net_per_demand=stats.fmean(values[a]))
            for a, row in sums.items()
        }
        z = stats.NormalDist().inv_cdf(1 - 0.025 / (8 * 3))
        contrasts = {}
        for a in ARMS[:-1]:
            diff = [x - y for x, y in zip(values["I"], values[a])]
            mean = stats.fmean(diff)
            half = z * stats.stdev(diff) / n**0.5
            contrasts[a] = [mean, mean - half, mean + half]
        summary[label] = dict(
            arms=arms,
            I_minus=contrasts,
            strata={k: {a: stats.fmean(zs) for a, zs in v.items()} for k, v in strata.items()},
        )
    result = dict(
        histories=n,
        training=250,
        margin=prior,
        cases=summary,
        broad_gain=all(x[1] > 0 for v in summary.values() for x in v["I_minus"].values()),
    )
    (root / "economics.json").write_text(json.dumps(result, indent=2))
    print("I - D", summary["base"]["I_minus"]["D"], "general advantage", result["broad_gain"])


if __name__ == "__main__":
    run()
