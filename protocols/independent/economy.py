"""Matched simulation in octas. Measured fees calibrate transfers, not social value."""

import json
import math
import os
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, stdev

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sovereign"))
from services import compute, consume, demand, digest, verify

R = Path(os.environ["R"])
SERVICES = ["layout", "data", "audit", "reconciliation"]
COST = [390000, 350000, 400000, 410000]
SCENARIOS = "healthy scarcity shocks correlated founder replacement verification congestion capital repeat directory delayed".split()


def product(service, n):
    job = demand(1100000 + n)
    if service == "reconciliation":
        claims = [(i % 12, x) for i, x in enumerate(job["samples"])]
        # Deduplicate item identifiers. Check via a second, reverse scan.
        result = sorted(dict(claims).items())
        assert result == [
            (i, next(x for k, x in reversed(claims) if i == k)) for i in range(12)
        ]
        return result
    result = compute(service, job)
    assert verify(service, job, result)
    return consume(service, job, result)


def market():
    rnd = random.Random(110083)
    trace = []
    outputs = []
    for i in range(10):
        budget = 6000000 + i * 1300000
        record = Counter()
        loss = Counter()
        for n in range(36):
            s = rnd.randrange(4)
            service = SERVICES[s]
            local = rnd.randrange(350000, 1900000)
            benefit = rnd.randrange(480000, 1600000)
            choices = [(local, "local"), (benefit, "abstain")]
            for k, p in enumerate(("peer", "replicated", "market", "standing")):
                if k == 3 and not record[service, "market"]:
                    continue
                price = (
                    COST[s]
                    + [320000, 450000, 350000, 290000][k]
                    + rnd.randrange(150000)
                )
                total = price + 150000
                if total <= budget and rnd.random() < [0.6, 0.85, 0.93, 0.85][k]:
                    choices.append((total + loss[service, p], p))
            score, chosen = min(choices)
            amount = 0
            repeat = False
            ok = False
            if chosen != "abstain":
                work = product(service, 36 * i + n)
                ok = chosen == "local" or rnd.random() > (
                    0.09 if chosen == "peer" else 0.025
                )
                if chosen != "local":
                    amount = score - loss[service, chosen] if ok else 0
                    budget -= amount
                    loss[service, chosen] = loss[service, chosen] // 2 + (
                        0 if ok else 260000
                    )
                    repeat = bool(ok and record[service, chosen])
                    record[service, chosen] += int(ok)
                if ok:
                    outputs.append(work)
            assert budget >= 0
            trace.append(
                dict(
                    buyer=i,
                    service=service,
                    route=chosen,
                    paid=amount,
                    remaining=budget,
                    repeat=repeat,
                    success=ok,
                )
            )
    return dict(
        trace=trace,
        outputs=outputs,
        repeat=sum(x["repeat"] for x in trace),
        purchases=sum(bool(x["paid"]) for x in trace),
        routes=Counter(x["route"] for x in trace),
    )


def history(events, native, fee, multiplier):
    capital = [events[0][0]] * 10
    count = Counter()
    seen = set()
    for _, buyer, value, cost, vc, attempts, bad, late, available in events:
        price = cost + 230000
        transfer = fee if native else 0
        total = price + 150000 + transfer
        if not available or total >= value or total > capital[buyer]:
            continue
        capital[buyer] -= total
        done = not bad and attempts <= 3 and not late
        count["unresolved"] += int(not bad and not done)
        count["locked"] += total * int(not bad and not done)
        count["attempted"] += 1
        count["success"] += done
        count["repeat"] += int(done and buyer in seen)
        if done:
            seen.add(buyer)
        else:
            if bad:
                capital[buyer] += total
        recovery = (min(attempts, 3) - 1) * 20000
        # Fee transfers and coordination transfers cancel. Operator cost is
        # a sensitivity assumption, not measured CPU converted into currency.
        opcost = (52000 if native else 22000) * multiplier + recovery
        count["fees"] += transfer * done
        count["consumer"] += (value - total) * done
        count["provider"] += price * done - cost
        count["verifier"] += 100000 * done - vc
        count["operator"] += (50000 + transfer) * done - opcost
        count["recovery"] += recovery
        count["net"] += value * done - cost - vc - opcost
    assert count["net"] == sum(
        count[k] for k in ["consumer", "provider", "verifier", "operator"]
    )
    count["participants"] = len(seen)
    count["deficit"] = max(0, -count["verifier"])
    return count


def ci(xs):
    d = 1.96 * stdev(xs) / math.sqrt(len(xs))
    return [mean(xs) - d, mean(xs) + d]


def study(fee):
    rnd = random.Random(110083)
    deltas = defaultdict(list)
    totals = defaultdict(Counter)
    breakdown = defaultdict(list)
    for i in range(10000):
        case = SCENARIOS[i % len(SCENARIOS)]
        events = []
        for j in range(24):
            # Identical eligibility, persistent state, 5 of 7 responses and
            # three opportunities in either system. Crash model only.
            attempts = 4
            for a in range(1, 4):
                down = sum(
                    n
                    for n in [2, 2, 1, 2]
                    if rnd.random() < (0.28 if case == "correlated" else 0.06)
                )
                if case == "founder":
                    down = max(2, down)
                if down <= 2 and rnd.random() > (
                    0.48 if case == "congestion" else 0.04
                ):
                    attempts = a
                    break
            events.append(
                (
                    1200000 if case == "capital" else 5200000,
                    rnd.randrange(3 if case == "repeat" else 10),
                    rnd.randrange(600000, 2500000 if case == "shocks" else 1750000),
                    rnd.choice(COST),
                    rnd.randrange(90000, 260000)
                    if case == "verification"
                    else rnd.randrange(70000, 120000),
                    attempts,
                    rnd.random() < 0.045,
                    rnd.random() < (0.4 if case == "delayed" else 0.03),
                    rnd.random()
                    > (
                        0.5
                        if case in ["scarcity", "directory"]
                        else 0.32
                        if case == "replacement"
                        else 0.04
                    ),
                )
            )
        for scale in (0, 1, 3):
            d, t = [history(events, x, fee, scale) for x in [False, True]]
            delta = (t["net"] - d["net"]) / len(events)
            deltas[scale].append(delta)
            if scale == 1:
                totals["direct"].update(d)
                totals["native"].update(t)
                breakdown[case].append(delta)

    def report(c):
        return dict(
            c,
            net_per_demand=c["net"] / 240000,
            completion=c["success"] / 240000,
            repeat_rate=c["repeat"] / c["success"],
            participation=c["participants"] / 100000,
        )

    return dict(
        histories=10000,
        opportunities=240000,
        fee_octas=fee,
        paired95={k: ci(v) for k, v in deltas.items()},
        scenarios={k: mean(v) for k, v in breakdown.items()},
        systems={k: report(v) for k, v in totals.items()},
    )


def contention():
    rng = random.Random(110041)
    reports = []
    for load in [2, 5, 9, 18]:
        entries = []
        for tick in range(160):
            for i in range(load):
                actor = 0 if rng.random() < 0.68 else rng.randint(1, 9)
                entries.append(
                    (
                        tick,
                        tick + rng.randint(2, 12),
                        rng.randint(1, 7),
                        actor,
                        20 if actor == 0 else 1,
                        rng.random() > 0.035,
                    )
                )
        for policy in ("fee", "deadline", "account"):
            queue = []
            got = Counter()
            wait = []
            available = Counter()
            trace = []
            for tick in range(175):
                for i, (t, expiry, size, actor, fee, valid) in enumerate(entries):
                    if tick == t and valid:
                        queue.append(i)
                        available[actor] += 1
                queue = [i for i in queue if entries[i][1] > tick]

                def priority(i):
                    t, end, size, a, fee, _ = entries[i]
                    return dict(
                        fee=(-fee, t), deadline=(end, size), account=(got[a], t)
                    )[policy]

                room = 24
                for i in sorted(queue, key=priority):
                    t, _, size, a, _, _ = entries[i]
                    if size > room:
                        continue
                    room -= size
                    got[a] += 1
                    wait.append(tick - t)
                    queue.remove(i)
                    trace.append([i, tick])
            low = lambda x: sum(x.values()) - x[0]
            reports.append(
                dict(
                    load=load,
                    policy=policy,
                    submitted=len(entries),
                    eligible=sum(available.values()),
                    included=len(trace),
                    mean_wait=mean(wait),
                    high_share=got[0] / len(trace),
                    low_access=low(got) / low(available),
                    input=digest(entries),
                    inclusions=trace,
                )
            )
    return reports


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit(2)
    arg = sys.argv[1]
    if arg == "economics":
        receipts = json.loads((R / sys.argv[2] / "receipts.json").read_bytes())
        output = study(round(mean(r["gas"] for r in receipts if r["principal"])))
    else:
        output = {"market": market, "fairness": contention}[arg]()
    (R / (arg + ".json")).write_text(json.dumps(output))
    print(digest(output))
