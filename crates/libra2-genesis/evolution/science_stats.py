"""Matched economic histories, preregistered family and descriptive ablations."""

from collections import Counter
import math
from statistics import NormalDist, variance, fmean
from science_router import DEFAULT
from science_history import ARMS, NAMES, EQUAL, CASES, world, scenario
from science_search import number, value
from science_review import require, hash_, audit

CONTRASTS = ("EA", "ED", "FE", "GE", "GF", "HE", "HF", "IE", "IF", "IB")
PRIMARY = ("net", "on")
REGIMES = ("equalized", "measured")
PILOT = 12
FAMILY = len(CONTRASTS) * len(PRIMARY) * len(REGIMES)
Z = NormalDist().inv_cdf(1 - 0.05 / (2 * FAMILY))
FACTORS = (
    "fallback",
    "standing",
    "pooling",
    "advisory",
    "learning",
    "memory",
    "enforcement",
    "adaptive",
)
# Five independent columns plus three 3-way interactions. Odd generator
# weight ensures no main effect aliases a two-factor interaction.
FRACTION = [
    tuple((i & x).bit_count() % 2 for x in (1, 2, 4, 8, 16, 7, 11, 13))
    for i in range(32)
]


def margin(pair, metric):
    if metric == "on":
        return -0.03
    return -0.5 if pair == "IB" else 0.5


def matrix(days, params, rates, detail):
    out = {}
    count = 0
    for a in NAMES:
        if a == "J":
            continue
        p = params if a in "HIB" else DEFAULT
        m, e, c = scenario(days, a, p, rates, detail)
        if detail:
            audit(days, m, e, c, a, ARMS[a], rates)
            count += len(e)
        out[a] = m
    # Perfect staging, free input stock and unconstrained capacity relax all
    # costs except the least unavoidable labor capable of making the pair.
    best = sum(
        2 * x.value - min(2 * x.local + 16, 330 + 2 * x.quality) for x, _, _ in days
    )
    require(all(m["net"] <= best for m in out.values()))
    out["J"] = dict(net=best, on=len(days) * 2, demands=len(days) * 2)
    return out, count


def differences(rows, pair, metric):
    return [value(row[pair[0]], metric) - value(row[pair[1]], metric) for row in rows]


def size(key, params):
    sample = []
    for c in CASES:
        sample.append(
            [
                matrix(world(c, number(key, c, i)), params, EQUAL, False)[0]
                for i in range(PILOT)
            ]
        )
    need = {}
    for pair in CONTRASTS:
        need[pair] = {}
        for metric in PRIMARY:
            v = fmean(variance(differences(rows, pair, metric)) for rows in sample)
            effect = 0.03 if metric == "on" else 0.5
            need[pair][metric] = math.ceil(
                v * (Z + NormalDist().inv_cdf(0.8)) ** 2 / (effect**2 * len(CASES))
            )
    requirement = math.ceil(max(x[k] for x in need.values() for k in PRIMARY) * 1.5)
    n = max(math.ceil(10000 / len(CASES)), min(1000, requirement))
    return dict(
        required=need,
        n=n,
        adequate=n >= requirement,
        pilot_worlds=len(CASES) * PILOT,
        digest=hash_(sample),
        fwer_critical=Z,
        tests=FAMILY,
    )


def auxiliary(days, p, rates):
    contrasts = {}
    runs = []
    for bits in FRACTION:
        flags = list(bits)
        flags[5] = "transfer" if bits[5] else "own"
        flags[7] = "adaptive" if bits[7] else "full"
        m, e, c = scenario(days, "variant", p, rates, True, flags)
        audit(days, m, e, c, "variant", flags, rates)
        runs.append(value(m, "net"))
    for index, name in enumerate(FACTORS):
        contrasts[name] = (
            sum((2 * f[index] - 1) * y for f, y in zip(FRACTION, runs, strict=True))
            / 16
        )
    # Intervention path from local-only restrictions to the central comparator.
    target = list(ARMS["B"])
    labels = {}
    for label, k, v in (
        ("full", 0, 1),
        ("no_fallback", 0, 0),
        ("no_formation", 1, 0),
        ("no_pool", 2, 0),
        ("no_signal", 3, 0),
        ("no_learning", 4, 0),
        ("replacement_reset", 5, "own"),
        ("native", 6, 0),
        ("high_compute", 7, "full"),
    ):
        flags = target[:]
        flags[k] = v
        m, _, _ = scenario(days, "variant", p, rates, flags=flags)
        labels[label] = value(m, "net")
    replicated = {name: rates["replicated"] for name in EQUAL}
    labels["replicated"] = value(scenario(days, "I", p, replicated)[0], "net")
    return contrasts, labels


def generate(args):
    c, key, n, params, measured = args
    rows = []
    audit_count = 0
    secondary = []
    decisions = []
    for i in range(n):
        days = world(c, number(key, c, i))
        pair = {}
        for kind, rates in zip(REGIMES, (EQUAL, measured), strict=True):
            rec, count = matrix(days, params, rates, True)
            pair[kind] = rec
            audit_count += count
        require(pair["equalized"]["B"] == pair["equalized"]["I"])
        rows.append(pair)
        if i < 16:
            secondary.append(auxiliary(days, params, measured))
        if not i:
            for a in ("A", "B", "E", "F", "G", "H", "I"):
                report, steps, ending = scenario(
                    days, a, params if a in "BHI" else DEFAULT, measured, True
                )
                decisions.append(dict(arm=a, report=report, steps=steps, ending=ending))
    return dict(
        case=c,
        rows=rows,
        audited_events=audit_count,
        secondary=secondary,
        examples=decisions,
    )


def per_arm(rows, a):
    t = Counter()
    for row in rows:
        t.update(row[a])
    return dict(
        net=fmean(value(r[a], "net") for r in rows),
        on=fmean(value(r[a], "on") for r in rows),
        totals=dict(t),
    )


def summarize(blocks, kind):
    strata = [[r[kind] for r in b["rows"]] for b in blocks]
    pooled = [r for rows in strata for r in rows]
    stats = {a: per_arm(pooled, a) for a in NAMES}
    for a in NAMES:
        stats[a]["regret"] = stats["J"]["net"] - stats[a]["net"]
    comparisons = {}
    for pair in CONTRASTS:
        comparisons[pair] = {}
        for endpoint in PRIMARY:
            x = [differences(rows, pair, endpoint) for rows in strata]
            effect = fmean(fmean(r) for r in x)
            se = math.sqrt(sum(variance(r) / len(r) for r in x)) / len(x)
            low = effect - Z * se
            comparisons[pair][endpoint] = dict(
                effect=effect,
                lower=low,
                upper=effect + Z * se,
                passes=low > margin(pair, endpoint),
            )
    by_case = {
        c: {a: per_arm(rows, a) for a in NAMES}
        for c, rows in zip(CASES, strata, strict=True)
    }
    return dict(pooled=stats, intervals=comparisons, by_case=by_case)


def reports(blocks, d, rates):
    economic = {kind: summarize(blocks, kind) for kind in REGIMES}
    economic.update(
        arms=NAMES,
        worlds=len(CASES) * d["power"]["n"],
        rates=rates,
        registry=hash_(d),
        commitments={b["case"]: hash_(b) for b in blocks},
        audited_events=sum(b["audited_events"] for b in blocks),
    )
    economic["demands"] = economic["equalized"]["pooled"]["A"]["totals"]["demands"]
    primary = economic["measured"]["pooled"]

    def gate(pairs):
        checks = [
            economic[k]["intervals"][p][m]
            for k in REGIMES
            for p in pairs
            for m in PRIMARY
        ]
        return (
            "PASS"
            if all(x["passes"] for x in checks) and d["power"]["adequate"]
            else (
                "FAIL"
                if any(
                    economic[k]["intervals"][p][m]["upper"] <= margin(p, m)
                    for k in REGIMES
                    for p in pairs
                    for m in PRIMARY
                )
                else "INCONCLUSIVE"
            )
        )

    candidates = {a: gate([a + "E", a + "F"]) for a in "GHI"}
    economic["gates"] = dict(
        G40=gate(("EA", "ED")),
        G41=gate(("FE",)),
        G42=next(
            x for x in ("PASS", "INCONCLUSIVE", "FAIL") if x in candidates.values()
        ),
        G44=gate(("IB",)),
    )
    economic["promotion"] = dict(
        default="fixed",
        challengers=candidates,
        approved=False,
        note="Economic bounds alone cannot promote an arm. Individual incentives, native confirmation and safety are independent requirements.",
    )
    dividends = {}
    for k in REGIMES:
        dividends[k] = {}
        for a in "BCDEFGHI":
            x = economic[k]["pooled"][a]["totals"]
            n = x["cooperation"]
            dividends[k][a] = dict(
                count=n,
                predicted=x["predicted"] / 100,
                realized=x["realized"] / 100,
                mean_absolute=x["absolute"] / 100 / n if n else None,
                underperformed=x["incorrect"],
                optimistic_bias=(
                    (x["predicted"] - x["realized"]) / 100 / n if n else None
                ),
            )
    cells = [pair for b in blocks for pair in b["secondary"]]
    fx = {s: fmean(e[0][s] for e in cells) for s in FACTORS}
    toggles = {s: fmean(e[1][s] - e[1]["full"] for e in cells) for s in cells[0][1]}
    bridge = {}
    for a in "ADEFGHI":
        gap = (
            lambda r: economic[r]["pooled"]["B"]["net"]
            - economic[r]["pooled"][a]["net"]
        )
        bridge[a] = dict(
            equalized=gap("equalized"),
            measured=gap("measured"),
            changed_prices_and_responses=gap("measured") - gap("equalized"),
        )
    decomposition = dict(
        bridge=bridge,
        measured_factorial=fx,
        toggles_from_central=toggles,
        fractional_worlds=len(cells),
        arm_count=len(FRACTION),
        design="32-run resolution IV. Effect is on minus off in welfare units per demand.",
        interpretation="B and I use the same planner and action space. Their measured gap includes behavioral responses to enforcement prices. Equal-price B and I coincide by construction.",
    )
    return economic, dividends, decomposition
