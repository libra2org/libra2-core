"""Paired histories. Values in thousands of test octas. No network effects inferred from this model."""

from audit14 import *
import random, statistics as st, gzip

ARMS = "ABCDEFGHI"
ENV = [
    "abundant",
    "scarce",
    "specialist",
    "customer exit",
    "supplier exit",
    "partial loss",
    "review shortage",
    "conflict",
    "correlated outage",
    "demand shift",
    "low margin",
    "delay",
    "repeat",
    "entry",
    "volatile",
    "fallback",
    "succession",
    "joint exit",
]


# Deterministic bounds and publicly visible prior hazards only.
def choose(costs, bounty, risk, trust, eligible):
    options = [(bounty, "I")]
    for arm, cost in costs.items():
        if not eligible[arm] or (arm == "B" and risk / (1 + trust) > 0.12):
            continue
        options.append((cost, arm))
    return min(options)[1]


def shocks(seed, i):
    r = random.Random(seed * 100000 + i)
    e = i % 18
    inv = 32 if e == 0 else 6 if e == 1 else r.randint(12, 22)
    events = []
    for t in range(24):
        value = (
            r.randrange(120, 170)
            if e == 10
            else r.randrange(65, 650) if e == 9 else r.randrange(170, 440)
        )
        price = r.randrange(40, 280) if e == 14 else r.randrange(65, 106)
        p = 0.4 if e in (3, 17) else 0.01 if e in (0, 12) else 0.12
        customer = r.random() < p
        pre = r.random() < (0.33 if e == 4 else 0.05)
        alt = r.random() < (0.9 if e == 15 else 0.42)
        events.append(
            dict(
                value=value,
                rate=price,
                p=p,
                exit=customer,
                succession=e == 16 and t == 10,
                quote=r.random() > 0.045,
                pre=pre,
                backup=alt,
                unavailable=r.random() < (0.35 if e == 6 else 0.02),
                partial=r.random() < (0.33 if e == 5 else 0.035),
                bad=r.random() < (0.28 if e == 7 else 0.045),
                outage=(e == 17 and customer)
                or r.random() < (0.45 if e == 8 else 0.04),
                delay=r.randint(3, 7) if e == 11 else r.randint(1, 2),
                specialist=e == 2 or r.random() < 0.16,
                demand=2 if r.random() < (0.6 if e == 1 else 0.22) else 1,
                supplier=t % 5 if e == 13 else r.randrange(2),
                prior=5 if e == 12 else 0,
            )
        )
    return inv, events


def simulate(policy, inventory, events, cal, detail=False):
    a = collections.Counter()
    remaining = inventory
    budget = 4300
    held = 0
    counts = collections.Counter()
    trades = collections.Counter()
    records = []
    default = 0
    for t, x in enumerate(events):
        n = x["demand"]
        rate = x["rate"] * n
        p = x["p"]
        s = x["supplier"]
        trust = trades[s] + x["prior"]
        price = rate + 80
        value = x["value"] * n
        fees = {
            "A": 0,
            "B": 2,
            "C": 13,
            "D": 20,
            "E": 23,
            "F": cal["settlement"],
            "G": cal["settlement"] + 6,
        }
        local = 167 * n
        costs = {
            k: (
                local
                if k == "A"
                else price
                + fees[k]
                + x["delay"] * price * 0.002
                + (p * rate / (1 + trust) if k == "B" else 0)
                + (p * value if k != "G" else 0.02 * value)
            )
            for k in fees
        }
        eligible = {
            k: remaining >= n
            and (
                k == "A"
                and not x["specialist"]
                and budget >= local
                or k != "A"
                and x["quote"]
                and not x["unavailable"]
                and budget >= price + fees[k]
            )
            for k in fees
        }
        arm = choose(costs, value, p, trust, eligible) if policy == "H" else policy
        outcome = "declined"
        if remaining < n:
            outcome = "depleted"
        elif arm == "I":
            outcome = "abstain"
        elif arm != "A" and not x["quote"]:
            outcome = "no quote"
        elif arm != "A" and x["unavailable"]:
            outcome = "no review"
        elif eligible[arm] and costs[arm] < value:
            direct = arm == "A"
            charge = fees[arm]
            loss = 0
            work = 0
            consumed = 0
            delivery = 0
            supplier = review = admin = 0
            recovered = 0
            penalty = 0
            delay = x["delay"]
            recovery = 0
            capital = 0
            comm = 0 if direct else 2
            if direct:
                consumed = n
                work = local - 38 * n
                delivery = value if not x["exit"] else 0
                outcome = "local"
            else:
                # All funded operators durably recover after the same outage.
                recovery = (
                    7 * int(x["outage"])
                    + 6 * int(x["pre"] and x["backup"])
                    + 4 * int(x["succession"])
                )
                recovered = int(recovery > 0)
                delay += int(x["outage"]) + int(x["pre"] and x["backup"])
                if arm != "B":
                    capital = 0.002 * price * delay
                if x["pre"] and not x["backup"]:
                    outcome = "unused refund"
                else:
                    consumed = 1 if x["partial"] else n
                    work = 20 * consumed
                    if x["partial"]:
                        outcome = "unresolved"
                        if arm != "B":
                            loss = price
                        else:
                            a["uncompensated"] += rate
                    else:
                        review = 60
                        if x["bad"]:
                            outcome = "dispute"
                        else:
                            outcome = "paid"
                            if arm == "B" and x["exit"]:
                                outcome = "default"
                                a["uncompensated"] += rate
                                default += 1
                            else:
                                supplier = rate
                                admin = 20
                                trades[s] += 1
                                counts[s] += 1
                            delivery = value if not x["exit"] or arm == "G" else 0
                            if not delivery:
                                a["unconsumed"] += 1
                            if delay > 3:
                                penalty = min(delivery, 22 * (delay - 3))
                a["lockedPeriods"] += 0 if arm == "B" else price * delay
            inputCost = 38 * consumed
            remaining -= consumed
            held += loss
            # Frozen capital remains a balance. Carry costs accrue on every subsequent period.
            buy = (
                delivery
                - penalty
                - charge
                - comm
                - capital
                - recovery
                - supplier
                - review
                - admin
            )
            if direct:
                buy -= inputCost + work
            supply = 0 if direct else supplier - inputCost - work
            verify = review - cal["review"] if review else 0
            institution = admin - (5 if admin else 0)
            a.update(
                dict(
                    buyer=buy,
                    supplier=supply,
                    verifier=verify,
                    enterprise=institution,
                    gross=delivery,
                    used=consumed,
                    production=work,
                    material=inputCost,
                    communication=comm,
                    adminCost=5 if admin else 0,
                    verification=cal["review"] if review else 0,
                    reviews=int(bool(review)),
                    recovery=recovery,
                    recoveries=recovered,
                    settlement=charge,
                    carry=capital,
                    delays=penalty,
                    fulfilled=int(delivery > 0),
                    onTime=int(delivery > 0 and not penalty),
                )
            )
            budget += buy - loss
        carry = held * 0.002
        a["lockedPeriods"] += held
        a["uncertainty"] += carry
        a["buyer"] -= carry
        budget -= carry
        a[outcome] += 1
        a["selected" + arm] += 1
        a["insolvent"] = int(bool(a["insolvent"] or budget < 0))
        if detail:
            records.append([t, arm, outcome, round(budget, 3), held, remaining])
    a["stock"] = remaining
    a["residual"] = 38 * remaining
    a["held"] = held
    a["utilization"] = a["used"] / inventory
    a["concentration"] = sum((n / sum(counts.values())) ** 2 for n in counts.values())
    a["surplus"] = sum(a[k] for k in ("buyer", "supplier", "verifier", "enterprise"))
    require(
        abs(
            a["surplus"]
            - (
                a["gross"]
                - sum(
                    a[k]
                    for k in (
                        "production",
                        "material",
                        "communication",
                        "adminCost",
                        "verification",
                        "recovery",
                        "settlement",
                        "carry",
                        "delays",
                        "uncertainty",
                    )
                )
            )
        )
        < 1e-6
    )
    require(a["stock"] + a["used"] == inventory)
    if detail:
        a["timeline"] = records
    return a


def interval(xs):
    m = st.mean(xs)
    sd = st.stdev(xs)
    d = 3.0 * sd / math.sqrt(len(xs))
    return dict(
        mean=m,
        low=m - d,
        high=m + d,
        sd=sd,
        positive=sum(x > 0 for x in xs) / len(xs),
        p05=sorted(xs)[len(xs) // 20],
        p95=sorted(xs)[len(xs) * 19 // 20],
    )


def surface(cal):
    # One optional sensitivity slice. All recovery differences are assumptions.
    rows = []
    for (
        value,
        prob,
        lgd,
        review,
        consensus,
        duration,
        share,
        recovery,
        repeat,
    ) in product(
        (130, 300, 1500),
        (0, 0.05, 0.25, 0.6),
        (0.5, 1),
        (25, 70),
        (0, cal["settlement"]),
        (1, 7),
        (0.25, 1),
        (0.5, 1),
        (0, 5),
    ):
        loss = value * prob * lgd * share / (1 + repeat)
        base = 90 + review + duration * 0.35
        costs = dict(
            A=245,
            B=base + 2 + loss,
            C=base + 13 + loss * 0.24,
            D=base + 20 + loss * 0.1,
            E=base + 23 + loss * 0.09,
            F=base + consensus + loss * (1 - recovery),
            G=base + consensus + 6 + loss * (1 - recovery) * 0.2,
            I=value,
        )
        rows.append(
            [
                value,
                prob,
                lgd,
                review,
                consensus,
                duration,
                share,
                recovery,
                repeat,
                min(costs, key=costs.get),
                round(costs["D"] - costs["F"], 4),
            ]
        )
    return rows


from itertools import product


def study():
    d = runs()[0]
    report = read(d, "audit")
    selected = [
        t["gas"]
        for t in read(d, "native")
        if t["function"] in ("reserve", "begin", "deliver", "review", "settle")
        and t["success"]
    ]
    cal = dict(
        settlement=sum(selected) / 1000 / len(read(d, "market")["jobs"]),
        review=28 + report["reviewMs"]["p50"] * 0.01,
        pin=report["pin"],
        units="k test octas per history",
        evaluationSeed=14003,
        periods=24,
        histories=10000,
        code=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        register=hashlib.sha256((BASE / "register.md").read_bytes()).hexdigest(),
    )
    if (R / "freeze.json").exists():
        require(read(R, "freeze") == cal)
    else:
        write(R, "freeze", cal)
    for seed in (14001, 14002):
        for i in range(36):
            inv, ev = shocks(seed, i)
            require(
                simulate("D", inv, ev, cal)
                == rename(simulate("F", inv, ev, dict(cal, settlement=20)))
            )
    total = {arm: collections.Counter() for arm in ARMS}
    pairs = collections.defaultdict(list)
    groups = {e: collections.Counter() for e in ENV}
    examples = []
    with gzip.open(R / "histories.jsonl.gz", "wt") as f:
        for i in range(cal["histories"]):
            inv, ev = shocks(cal["evaluationSeed"], i)
            data = {k: simulate(k, inv, ev, cal, i < 18) for k in ARMS}
            if i < 18:
                examples.append(
                    dict(
                        environment=ENV[i],
                        initial=inv,
                        events=ev,
                        arms=json.loads(json.dumps(data)),
                    )
                )
            for k, a in data.items():
                a.pop("timeline", None)
                total[k].update(a)
                groups[ENV[i % 18]][k] += a["surplus"]
            groups[ENV[i % 18]]["n"] += 1
            for k in "CDEG":
                pairs["F-" + k + " surplus"].append(
                    data["F"]["surplus"] - data[k]["surplus"]
                )
            for k in "ABCDEFGI":
                pairs["H-" + k + " buyer"].append(data["H"]["buyer"] - data[k]["buyer"])
            pairs["F verifier"].append(data["F"]["verifier"])
            f.write(json.dumps([i, inv, ev, data], separators=(",", ":")) + "\n")
    means = {k: {j: v / 10000 for j, v in a.items()} for k, a in total.items()}
    intervals = {k: interval(v) for k, v in pairs.items()}
    for g in groups.values():
        n = g.pop("n")
        for k in ARMS:
            g[k] /= n
    result = dict(
        calibration=cal,
        means=means,
        intervals=intervals,
        groups=groups,
        examples=examples,
        thresholds={
            m: 0.01 * abs(max(means[k][m] for k in "ABCDEFGI"))
            for m in ("buyer", "surplus")
        },
    )
    write(R, "economics", result)
    write(R, "surface", surface(cal))
    print(cal)
    for k, v in means.items():
        print(
            k, *(round(v.get(j, 0), 3) for j in ("buyer", "verifier", "surplus", "fulfilled"))
        )
    print(intervals)


def rename(counter):
    counter["selectedD"] = counter.pop("selectedF", 0)
    return counter


if __name__ == "__main__":
    study()
