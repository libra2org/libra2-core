"""Held-out continuity choices. Only synthetic inputs leave the evaluator for local inference."""

from packets import *
import random, itertools, statistics

sys.path.insert(0, str(HERE.parent / "exchange"))
from skills import MODELS, infer

fields = ["decision", "archive", "supplier", "reserve", "negotiate"]
limits = [3, 1, 1, 1, 1]
schema_plan = dict(
    type="object",
    additionalProperties=False,
    required=fields,
    properties={
        k: dict(type="integer", minimum=0, maximum=u) for k, u in zip(fields, limits)
    },
)


def payoff(x, p, risk):
    require(isinstance(p, dict) and set(p) == set(fields), "schema")
    require(
        all(type(p[k]) == int and 0 <= p[k] <= u for k, u in zip(fields, limits)),
        "domain",
    )
    action, archive, b, reserve, ask = [p[k] for k in fields]
    if action >= 2:
        require(not any((archive, b, reserve, ask)), "suspended spending")
        require(action != 3 or not x["claim"], "liability")
        return -15000 if action == 2 else -9000
    require(action or not b, "legacy method")
    require(b or x["stock"] >= x["need"], "capacity")
    cost = (
        145000
        + archive * 14000
        + b * 38000
        + reserve * 31000
        + ask * 12500
        + action * 13000
    )
    require(cost <= x["free"], "reserve")
    revenue = x["price"] + ask * x["uplift"]
    kept = min(100, archive * 30 + reserve * 50 + action * 10 + b * 10)
    return revenue * (10000 - risk * (100 - kept)) // 10000 - cost


def solve(x, risk):
    choices = []
    for values in itertools.product(*(range(n + 1) for n in limits)):
        p = dict(zip(fields, values))
        try:
            choices.append((payoff(x, p, risk), p))
        except ValueError:
            pass
    return max(choices, key=lambda a: a[0])[1]


def study():
    rng = random.Random(15003)
    rows = []
    for i in range(12):
        x = dict(
            free=rng.randint(145, 360) * 1000,
            claim=rng.randrange(2),
            stock=rng.randint(1, 5),
            need=rng.randint(2, 4),
            price=rng.randint(140, 360) * 1000,
            uplift=rng.choice([0, 24000]),
            risk=rng.randrange(5, 85),
        )
        x["recentLosses"] = sum(rng.randrange(100) < x["risk"] for _ in range(10))
        realized = 100 * int(rng.randrange(100) < x["risk"])
        prompt = (
            """Maximize expected test octas. All five choices are integers. decision 0 legacy (supplier 0 only), 1 adapt (either supplier), 2 suspend (-15000), 3 wind (-9000 prohibited if claim). For 2 or 3 all other choices zero. Otherwise choose binary archive, supplier, reserve and negotiate. Supplier zero needs stock>=need. Cost=145000+14000*archive+38000*supplier+31000*reserve+12500*negotiate+13000*decision must not exceed free. Revenue price+uplift*negotiate. In interruption (risk percent; recentLosses over 10) retain only 30*archive+50*reserve+10*decision+10*supplier percent of revenue. """
            + json.dumps(x)
        )
        start = time.monotonic_ns()
        best = solve(x, x["risk"])
        solver = (time.monotonic_ns() - start) // 1000
        fixed = dict.fromkeys(fields, 0)
        pause = dict(fixed, decision=2)
        thresh = pause if x["risk"] >= 50 else fixed
        policies = dict(
            fixed=fixed,
            threshold=thresh,
            optimizer=best,
            learned=solve(x, (x["recentLosses"] + 1) * 100 // 12),
            hindsight=solve(x, realized),
        )
        for model in sorted(MODELS):
            start = time.monotonic_ns()
            p = None
            tokens = 0
            reason = ""
            try:
                p, tokens = infer(model, prompt, schema_plan)
                payoff(x, p, x["risk"])
            except Exception as err:
                reason = str(err)[:120] or type(err).__name__
            us = (time.monotonic_ns() - start) // 1000
            plans = dict(
                policies,
                model=p,
                hybrid=(
                    best
                    if reason or payoff(x, p, x["risk"]) < payoff(x, best, x["risk"])
                    else p
                ),
            )
            values = {}
            for k, a in plans.items():
                try:
                    values[k] = payoff(x, a, realized)
                except ValueError:
                    values[k] = payoff(x, pause, realized)
            values["model"] -= us / 1000
            values["optimizer"] -= solver / 1000
            values["hybrid"] -= (us + solver) / 1000
            rows.append(
                dict(
                    case=i,
                    inputs=x,
                    realized=realized,
                    model=model,
                    plans=plans,
                    reason=reason,
                    tokens=tokens,
                    micros=us,
                    solver=solver,
                    net=values,
                )
            )
            print(i, model, tokens, reason, flush=True)
    save(Path(os.environ["R"]) / "intelligence.json", rows)


if __name__ == "__main__":
    study()
