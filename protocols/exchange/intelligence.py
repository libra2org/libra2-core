"""A bounded planner can propose a computation graph. It has no wallet or network route to a validator."""

from skills import *
import os, statistics, random
from pathlib import Path

R = Path(os.environ["R"])
# Multiples of 1,000 octas, never a real currency.
PRICES = dict(extract=34, cut=100, inspect=40, schedule=21, batch=23)
SCHEMA = dict(
    type="object",
    properties=dict(
        steps=dict(
            type="array", items=dict(type="string", enum=list(PRICES)), minItems=2, maxItems=5
        )
    ),
    required=["steps"],
    additionalProperties=False,
)


def authorize(proposal, budget):
    check(type(proposal) == dict and set(proposal) == {"steps"})
    steps = proposal["steps"]
    check(
        type(steps) == list
        and 2 <= len(steps) <= 5
        and all(type(s) == str and s in PRICES for s in steps)
    )
    check(len(steps) == len(set(steps)) and sum(PRICES[s] for s in steps) <= budget)
    check(steps[:2] == ["cut", "inspect"] and set(steps) <= set(["cut", "inspect", "schedule"]))
    return steps


def execute(steps, job):
    out = {}
    for s in steps:
        if s == "cut":
            out[s] = pack(job, [])
        elif s == "inspect":
            out[s] = inspect(job, [], out["cut"])
        else:
            out[s] = work(s, dict(durations=job), 0)["result"]
            check([job[i] for i in out[s]] == sorted(job))
    order = out.get("schedule", range(len(job)))
    elapsed = list(itertools.accumulate(job[i] for i in order))
    return dict(
        results=out,
        completion=sum(elapsed),
        value=3000 - sum(elapsed) - sum(PRICES[s] for s in steps),
    )


def trial(model, job, budget):
    fallback = ["cut", "inspect"]
    plans = [fallback] + ([fallback + ["schedule"]] if budget >= 161 else [])
    controls = [execute(p, job) for p in plans]
    fixed = controls[0]["value"]
    best = max(r["value"] for r in controls)
    prompt = f"Choose a list of services. For lengths {job}, cut first then inspect is mandatory. Optionally append schedule to sort shortest first if reduction in sum of completion times exceeds 21 and budget allows. Prices {PRICES}. Budget {budget}. No other actions."
    start = time.monotonic_ns()
    candidate = None
    error = ""
    tokens = 0
    try:
        candidate, tokens = infer(model, prompt, SCHEMA)
        accepted = authorize(candidate, budget)
    except Exception as exc:
        error = type(exc).__name__
        accepted = fallback
    micros = (time.monotonic_ns() - start) // 1000
    result = execute(accepted, job)
    return dict(
        model=model,
        job=job,
        budget=budget,
        proposal=candidate,
        accepted=accepted,
        error=error,
        micros=micros,
        tokens=tokens,
        fixed=fixed,
        optimum=best,
        hybrid=max(fixed, result["value"]),
        delta=result["value"] - best,
        **result,
    )


def study():
    rng = random.Random(13002)
    train = [[rng.randrange(25, 71) for i in range(5)] for _ in range(150)]

    # Use historical mean schedule gains by disorder bucket.
    def bucket(job):
        return sum(a > b for a, b in zip(job, job[1:]))

    bins = collections.defaultdict(list)
    for t in train:
        bins[bucket(t)].append(
            execute(["cut", "inspect", "schedule"], t)["value"]
            - execute(["cut", "inspect"], t)["value"]
        )
    cases = [
        ([68, 54, 37, 27], 180),
        ([65, 50, 34, 31], 155),
        ([26, 28, 41, 42], 180),
        ([70, 26, 62, 36, 29], 170),
    ]
    rows = []
    for job, budget in cases:
        for model in MODELS:
            r = trial(model, job, budget)
            r["learned"] = execute(
                ["cut", "inspect"]
                + ["schedule"] * int(budget >= 161 and statistics.mean(bins[bucket(job)]) > 0),
                job,
            )["value"]
            rows.append(r)
            print(model, r["accepted"], r["error"], r["tokens"], r["delta"], flush=True)
    bad = trial("unapproved", cases[0][0], 180)
    check(bad["error"] and bad["value"] == bad["fixed"])
    for x in [
        ["settle", "inspect"],
        ["cut", "inspect", "schedule"],
        ["cut", "cut"],
        ["inspect", "cut"],
    ]:
        try:
            authorize(dict(steps=x), 150)
        except ValueError:
            continue
        raise AssertionError("invalid proposal accepted")
    (R / "ai.json").write_text(json.dumps(dict(trials=rows, fallback=bad), indent=2))


if __name__ == "__main__":
    study()
