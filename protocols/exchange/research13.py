"""Matched-history sensitivity study, denominated in illustrative micro-units.
Native prices and gas are recorded in octas. Gas is a private charge. A separate
resource time valuation is used in welfare. No consensus benefit is assumed.
"""

from accounting import R, check, run_dir, load
import random, statistics as st, json, collections
from statistics import NormalDist

ARMS = dict(
    A="local",
    B="peer",
    C="central",
    D="replicated",
    E="exchange",
    F="standing",
    G="institution",
    H="AI",
    I="two sources",
    J="verified institution",
)
INCIDENTS = [
    "lost",
    "unauthorized",
    "uncertain",
    "duplicate",
    "disagreement",
    "abandonment",
    "recovery",
    "operator",
    "continuity",
]


def sample(seed, n, obs):
    rng = random.Random(seed)
    for i in range(n):
        case = i % 9
        # The same exogenous draws and comparable inputs reach every policy.
        yield case, [
            (rng.choice(obs), rng.random(), rng.random(), rng.random(), rng.random(), rng.random())
            for _ in range(24)
        ]


def simulate(rows, case, arm, p, common=False):
    rate = (0.02, 0.1, 0.25)[case % 3]
    repeat = (0.3, 0.65, 0.95)[case // 3]
    native = arm in "EFGHIJ"
    count = sales = lost = trade = delay = work = paid = uncertain = 0
    last = None
    returning = True
    for tick, (o, incident, ix, loyal, alt, cost) in enumerate(rows):
        if not returning and loyal > repeat:
            continue
        if arm == "A":
            continue
        vendor = last if arm == "F" and last else o["seller"]
        price = dict(o["offers"])[vendor] - o["fee"]
        if vendor == o["seller"]:
            price = o["bid"]
        if arm == "I":
            price += int(price * 0.15)
        elapsed = p["delay"] if common or native else p["direct"]
        extra = p["inference"] if arm == "H" else 0
        provisional = o["sale"] - price - o["fee"] - elapsed * p["time"] - extra
        if provisional <= 0 or uncertain + price + o["fee"] > 650000:
            continue
        count += 1
        last = vendor
        returning = True
        delay += elapsed * p["time"] + extra
        # Opportunity cost of providing finite offcuts, independent of payment.
        work += p["material"] * o["saved"] + p["review"]
        if incident < rate:
            kind = INCIDENTS[int(ix * len(INCIDENTS))]
            if kind in ("lost", "uncertain", "disagreement", "abandonment", "continuity"):
                if kind == "uncertain":
                    uncertain += price + o["fee"]
                if kind == "abandonment" and arm == "I" and alt >= rate:
                    pass
                else:
                    lost += 1
                    returning = False
                    continue
            elif kind == "duplicate":
                work += p["review"] + p["material"] * o["saved"]
            elif kind == "unauthorized":
                paid += price
            elif kind in ("operator", "recovery"):
                delay += elapsed * p["time"] * (1 + cost)
        trade += price + o["fee"]
        sales += o["benefit"]
    welfare = sales - work - delay
    return [welfare / 24, count, lost, sales, work, delay, trade, paid, uncertain]


def evaluate(d):
    obs = load(d, "trades")
    users = load(d, "native")
    ai = load(R, "ai")["trials"]
    prices = st.mean(o["bid"] for o in obs)
    verify = st.mean(o["fee"] for o in obs)
    saved = st.mean(o["saved"] for o in obs)
    total = st.mean(o["sale"] for o in obs)
    gas = sum(
        t["gas"]
        for t in users
        if t["function"] in ("reserve", "settle", "certify", "purchase", "deliver") and t["success"]
    ) / len(obs)
    elapsed = st.mean(o["elapsed_ms"] for o in obs)
    # Direct access and specialist inventory have no measured counterfactual network time.
    # Primary matched comparison conservatively removes *all* latency differences.
    cfg = dict(
        material=160000,
        review=40000,
        time=5,
        delay=elapsed,
        direct=elapsed,
        inference=st.mean(o["micros"] for o in ai) / 1000 * 5,
    )
    pilot = [simulate(r, c, "J", cfg) for c, r in sample(13001, 90, obs)]
    training = [simulate(r, c, "J", cfg) for c, r in sample(13002, 900, obs)]
    model = {a: [] for a in ARMS}
    null = 0
    strata = [[] for i in INCIDENTS]
    for case, rows in sample(13003, 10000, obs):
        for a in ARMS:
            model[a].append(simulate(rows, case, a, cfg))
        control = simulate(rows, case, "D", cfg, True)
        null += control == model["J"][-1] == model["D"][-1]
        strata[case].append(model["J"][-1][0])
    check(null == 10000)
    z = NormalDist().inv_cdf(1 - 0.025 / 9)
    summaries = {}
    for a, rows in model.items():
        delta = [y[0] - x[0] for x, y in zip(rows, model["J"])]
        mu = st.mean(delta)
        half = z * st.stdev(delta) / 100
        summaries[a] = dict(
            arm=ARMS[a],
            means=list(map(st.mean, zip(*rows))),
            contrast=mu,
            interval=[mu - half, mu + half],
        )
    # Break-even relative to identical direct access. These are conditions, not forecasts.
    margin = total - prices - verify - gas
    curves = []
    for material in (0, 160000, 800000):
        for value_ms in (0, 5, 25, 100):
            for direct_ms in (0, elapsed / 2, elapsed):
                for prevented in (0, 0.25, 1):
                    extra = (elapsed - direct_ms) * value_ms + verify
                    cash = margin - elapsed * value_ms
                    curves.append(
                        dict(
                            material=material,
                            time=value_ms,
                            directMs=direct_ms,
                            preventableShare=prevented,
                            failureProbability=extra / (total * prevented) if prevented else None,
                            verificationCeiling=total - prices - gas - elapsed * value_ms,
                            minimumSale=prices + verify + gas + elapsed * value_ms,
                            minimumSavedBars=(
                                (cfg["review"] + elapsed * value_ms) / (800000 - material)
                                if material < 800000
                                else None
                            ),
                            minimumRelativeGain=(cfg["review"] + elapsed * value_ms)
                            / (800000 * saved),
                            maxLatencyMs=margin / value_ms if value_ms else None,
                            repeatsToRecoverSetup=(
                                __import__("math").ceil(
                                    sum(
                                        r["gas"]
                                        for r in users
                                        if r["function"] == "found"
                                        and r["role"].startswith("wallet")
                                    )
                                    / len(load(d, "queues"))
                                    / cash
                                )
                                if cash > 0
                                else None
                            ),
                        )
                    )
    result = dict(
        seeds=[13001, 13002, 13003],
        pilot=len(pilot),
        training=len(training),
        histories=null,
        periods=24,
        cfg=cfg,
        calibration=dict(ask=prices, verify=verify, gas=gas, bars=saved, marginBeforeTime=margin),
        columns="welfare per period vs local, attempts, failed, value, provision, time, transfers, unauthorized transfers, locked".split(
            ", "
        ),
        estimates=summaries,
        scenarios=list(map(st.mean, strata)),
        incidents=INCIDENTS,
        curves=curves,
        scope="Inventory access sensitivity, no observed relative settlement reliability. H charges inference only. J vs D common-policy null. Customer bounty and time/material valuations are assumptions. Null curve cells have no finite threshold.",
    )
    (R / "economics.json").write_text(json.dumps(result, indent=2))
    print(
        "histories",
        null,
        result["calibration"],
        {a: round(r["contrast"], 2) for a, r in summaries.items()},
    )


if __name__ == "__main__":
    evaluate(run_dir())
