"""Recompute matched estimands, economics and qualification from receipts."""

from common import *
from audit18 import runs, p95
from collections import Counter, defaultdict
from statistics import median, mean, stdev
import math, random

R = Path(os.environ["R"])
labels = "posted adaptive competitive clearing spot fixed_option forecast_option binding hybrid abstain control".split()
regimes = "stable growth collapse seasonal reversal shortage excess withdrawal entry materials storage verification small complex lead bias outage disappearance repeat concentration contention margins unused closure".split()
fields = "net demand served premiums waste missed switches exits turnover gas".split()


def ci(xs):
    se = stdev(xs) / math.sqrt(len(xs))
    return dict(
        n=len(xs),
        mean=mean(xs),
        interval=[mean(xs) - 2.7 * se, mean(xs) + 2.7 * se],
        mde=3.55 * se,
        lower5=sorted(xs)[len(xs) // 20],
    )


def experiment(gas):
    path = R / "histories.txt"
    with path.open("x") as f:
        sp.run([Path(os.environ["V"]) / "sim18", str(gas)], stdout=f, check=True)
    values = defaultdict(list)
    for pos, line in enumerate(path.open()):
        i, e, p, *row = map(int, line.split())
        require(
            i == pos // 11
            and p == pos % 11
            and e == i % 24 + 1
            and len(row) == len(fields)
        )
        if i < 480:
            continue
        values[labels[p]].append(row)
    require(len(values["control"]) == 10080 and values["control"] == values["hybrid"])
    report = {}
    for k, a in values.items():
        report[k] = dict(
            net=ci([x[0] / 200 for x in a]),
            averages={
                f: mean(col) / 200 for f, col in zip(fields, zip(*a)) if f != "exits"
            },
            closures=mean(int(x[7] >= 10) for x in a),
            meanExits=mean(x[7] % 10 for x in a),
        )

    def contrast(a, b):
        xs = [(x[0] - y[0]) / 200 for x, y in zip(values[a], values[b])]
        return dict(**ci(xs), regimes={e: ci(xs[j::24]) for j, e in enumerate(regimes)})

    return dict(
        policies=report,
        H2=contrast("competitive", "posted"),
        H3=contrast("forecast_option", "spot"),
        control=contrast("hybrid", "control"),
        gasProxy=gas,
        periods=200,
        heldout=10080,
    )


def market(audits):
    observations = []
    vendors = Counter()
    renewals = eligible = switched = unused = paid = benefit = fees = production = (
        overhead
    ) = 0
    customers = defaultdict(Counter)
    suppliers = defaultdict(Counter)
    gases = Counter()
    for a in audits:
        sales = {q["i"]: q for q in a["sales"]}
        prev = {}
        last = set()
        for q in sorted(a["opportunities"], key=lambda v: v["i"]):
            i = q["i"]
            n = q["buyer"]
            t = q["selected"]
            prices = [p for p in a["prices"] if p["bid"]["i"] == i]
            for x in prices:
                participant = ROLES[x["bid"]["seller"]]
                suppliers[participant]["offers"] += 1
                suppliers[participant]["withdrawals"] += int(x["bid"]["refuse"])
            good = any(
                not b["refuse"] and b["price"] + b["fee"] <= q["limit"]
                for b in q["bids"]
            )
            if n in prev and good:
                eligible += 1
            customers[n]["opportunities"] += 1
            if not t:
                customers[n]["declines"] += 1
            spent = 0
            if t:
                k = ROLES[t["seller"]]
                terms = next(x for x in prices if x["bid"]["seller"] == t["seller"])[
                    "costs"
                ]
                readiness = terms["readiness"]
                suppliers[k]["readiness"] += readiness
                production += readiness
                fees += t["fee"]
                spent += t["fee"]
                suppliers[k]["revenue"] += t["fee"]
                if i not in sales:
                    unused += t["fee"]
                    customers[n]["unusedFees"] += t["fee"]
                else:
                    suppliers[k]["sales"] += 1
                    suppliers[k]["revenue"] += t["price"] - 105000
                    suppliers[k]["production"] += terms["production"]
                    suppliers[k]["opportunity"] += terms["opportunity"]
                    production += terms["production"]
                    spent += t["price"]
                    vendors[k] += 1
                    customers[n]["consumed"] += 1
                    if n in prev and good:
                        renewals += 1
                        switched += int(k != prev[n])
                        customers[n]["repeat"] += 1
                    if (n, k) not in last:
                        suppliers[k]["acquired"] += 1
                    last.add((n, k))
                    prev[n] = k
            paid += spent
            benefit += q["benefit"]
            customers[n]["paid"] += spent
            customers[n]["benefit"] += q["benefit"]
            observations.append(
                dict(
                    pin=a["pin"][:8],
                    i=i,
                    buyer=n,
                    provider=t and ROLES[t["seller"]],
                    spend=spent,
                    benefit=q["benefit"],
                    forecast=q["forecast"],
                    actual=q["actual"],
                    method=q["method"],
                    kind=q["kind"],
                )
            )
        for row in a["rows"]:
            if 1 <= row["wave"] <= 5:
                gases[row["who"]] += row["gas"]
    for n, val in suppliers.items():
        val["margin"] = (
            val["revenue"]
            - gases[n]
            - val["production"]
            - val["readiness"]
            - val["opportunity"]
        )
    for n, val in customers.items():
        val["margin"] = val["benefit"] - val["paid"] - gases[n]
    sold = vendors.total()
    operators = {
        n: rate * sold - gases[n]
        for n, rate in dict(
            review=30000,
            watcher=20000,
            rescue=15000,
            relay=15000,
            steward=0,
            registrar=0,
        ).items()
    }
    return dict(
        orders=observations,
        suppliers=suppliers,
        customers=customers,
        operatorsAfterGas=operators,
        gas=gases,
        totalGas=gases.total(),
        total=sold,
        vendors=vendors,
        repeat=renewals,
        eligible=eligible,
        switches=switched,
        unused=unused,
        optionFees=fees,
        paid=paid,
        modeledBenefit=benefit,
        modeledCost=production,
        hhi=sum((v / sold) ** 2 for v in vendors.values()) if sold else None,
        netProxy=benefit - production - gases.total(),
        unobserved=[
            "demand after refusal",
            "energy",
            "administration",
            "hardware",
            "capital price",
            "physical independence",
            "external demand",
        ],
    )


def performance(audits):
    pairs = [
        [next(w for w in a["waves"] if w["batch"] == b) for b in (False, True)]
        for a in audits
    ]

    def rates(q):
        a, b = zip(*q)
        return [
            1 - median(x["gas"] for x in b) / median(x["gas"] for x in a),
            1 - p95([x["ms"] for x in b]) / p95([x["ms"] for x in a]),
            sum(x["ms"] for x in a) / sum(x["ms"] for x in b) - 1,
        ]

    import itertools

    interval = [
        [min(xs), max(xs)]
        for xs in zip(*(rates(q) for q in itertools.product(pairs, repeat=len(pairs))))
    ]
    return dict(
        pairs=pairs, rates=rates(pairs), range=interval, targets=[0.30, 0.25, 0.50]
    )


if __name__ == "__main__":
    a = [load(d / "audit.json") for d in runs()]
    require(len(a) == 3)
    m = market(a)
    perf = performance(a)
    proxy = round(m["totalGas"] / max(1, m["total"]))
    save(
        R / "economics.json",
        dict(native=m, performance=perf, simulation=experiment(proxy)),
    )
    print(m["total"], m["repeat"], m["eligible"], m["vendors"], perf["rates"])
