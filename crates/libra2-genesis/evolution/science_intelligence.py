"""Structured model challenger. Independent releases remain with the scorer."""

import hashlib, json, resource, random, statistics, time, os
from pathlib import Path


def cases():
    r = random.Random(909197)
    for i in range(24):
        grade = r.choice([0.5, 0.75, 0.95])
        prior = sum(r.random() < grade for _ in range(8))
        signal = r.random() < grade
        public = 0.86 if signal else 0.54
        quality = (prior + 3) / 12
        local = r.choice([300, 800, 1100, 1500])
        cost = r.choice([200, 500, 680])
        value = 2000
        yield dict(
            id=i,
            value=value,
            local_cost=local,
            pool_cost=cost,
            reliability=public,
            successful_calls=prior,
            calls=8,
            posterior=quality,
            limit_ms=r.choice([20, 70, 500]),
        ), int(r.random() < grade)


def request(c):
    return dict(
        model="qwen3:0.6b",
        prompt=(
            "A synthetic buyer can choose local or pooled service. Forecast pooled reliability p as the average of reliability and posterior. Choose pool only if p*(value-pool_cost)-(1-p)*70 exceeds value-local_cost. "
            'Return just {"route":"local"} or {"route":"pool"}. '
            + json.dumps(c, sort_keys=True)
        ),
        think=False,
        stream=False,
        format="json",
        options=dict(seed=90, temperature=0, num_predict=32, num_ctx=1024),
        keep_alive="1m",
    )


def parse(answer):
    try:
        v = json.loads(answer)
        if type(v) == dict and set(v) == {"route"} and v["route"] in ("pool", "local"):
            return v["route"]
    except (ValueError, TypeError):
        pass
    return "abstain"


def choice(name, case, model, risk_weight):
    prior = case["reliability"]
    post = case["posterior"]
    p = prior
    if name == "online":
        p = post
    if name in ("model", "hybrid", "adaptive"):
        p = (post + prior) / 2
    if name == "evolved":
        p = (risk_weight * prior + (100 - risk_weight) * post) / 100
    benefit = case["value"] - case["pool_cost"]
    margin = p * benefit - (1 - p) * 70 - case["value"] + case["local_cost"]
    optimum = "pool" if margin > 0 else "local"
    if name == "rule":
        return (
            ("pool" if case["local_cost"] - case["pool_cost"] >= 600 else "local"),
            p,
            False,
        )
    if name == "adaptive" and (abs(margin) > 100 or case["limit_ms"] < 100):
        return optimum, p, False
    if name in ("hybrid", "adaptive", "model"):
        vote = parse(model)
        # A bounded model may only break a close tie. The local trial grants no intent.
        if name == "model" or (abs(margin) <= 50 and vote != "abstain"):
            return vote, p, True
        return optimum, p, True
    return optimum, p, False


METHODS = ("rule", "optimized", "online", "evolved", "model", "hybrid", "adaptive")


def profile(payload, risk_weight):
    for (case, _), row in zip(cases(), payload["rows"], strict=True):
        samples = {}
        for name in METHODS:
            began = time.perf_counter_ns()
            cpu = time.process_time_ns()
            for _ in range(256):
                route, p, queried = choice(name, case, row["answer"], risk_weight)
            use = (time.process_time_ns() - cpu) / 256e6
            wall = (time.perf_counter_ns() - began) / 256e6
            start = time.perf_counter_ns()
            for _ in range(256):
                valid = route in ("pool", "local") and 0 <= p <= 1
            check = (time.perf_counter_ns() - start) / 256e6
            samples[name] = dict(
                wall=wall,
                cpu=use,
                verification_ms=check,
                valid=valid,
                route=route,
                p=p,
                queried=queried,
            )
        row["timings"] = samples
    payload["planner_maxrss"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return payload


def score(payload, weight):
    results = {}
    for name in METHODS:
        info = dict(
            valid=0,
            net=0,
            regret=0,
            brier=0,
            tokens=0,
            ms=0.0,
            cpu_ms=0.0,
            inference_ms=0.0,
            queries=0,
            verification_ms=0.0,
            late=0,
            deadline_net=0,
            converted={},
        )
        for (case, hidden), row in zip(cases(), payload["rows"], strict=True):
            if request(case) != row["request"]:
                raise ValueError("changed prompt")
            route, p, query = choice(name, case, row["answer"], weight)
            sample = row["timings"][name]
            if (route, p, query) != (sample["route"], sample["p"], sample["queried"]):
                raise ValueError("changed route")
            latency = sample["wall"] + sample["verification_ms"] + row["ms"] * query
            info["ms"] += latency
            info["cpu_ms"] += sample["cpu"] + row["cpu_ms"] * query
            info["inference_ms"] += row["eval_ms"] * query
            info["queries"] += int(query)
            info["verification_ms"] += sample["verification_ms"]
            info["tokens"] += (row["tokens"] + row["input_tokens"]) * query
            gains = {
                "local": case["value"] - case["local_cost"],
                "pool": case["value"] - case["pool_cost"] if hidden else -70,
                "abstain": 0,
            }
            gain = gains[route] / 100
            info["valid"] += int(route != "abstain")
            info["net"] += gain
            info["late"] += int(latency > case["limit_ms"])
            info["deadline_net"] += gain * int(latency <= case["limit_ms"])
            info["regret"] += max(gains.values()) / 100 - gain
            info["brier"] += (p - hidden) ** 2
        info["brier"] /= len(payload["rows"])
        for cost in (0, 0.025, 1, 10, 100):
            info["converted"][str(cost)] = (
                info["deadline_net"] - cost * info["ms"] / 1000
            )
        results[name] = info
    return dict(
        totals=results,
        identity=payload["model"],
        runtime=payload["runtime"],
        manifest=payload["manifest"],
        comparisons=len(payload["rows"]),
        adaptive_calls_avoided=results["hybrid"]["queries"]
        - results["adaptive"]["queries"],
        planner_maxrss=payload["planner_maxrss"],
        runtime_maxrss=payload["runtime_maxrss"],
        runtime_cpu_seconds=payload["runtime_cpu_seconds"],
        note="Paired offline response reuse. Gross utility excludes inference cost. Converted includes deadline expiry and sensitivity to unit cost per wall second. Client CPU excludes model subprocesses, which are reported once at the trial level. Memory is process high-water ru_maxrss. Forecast scores use the supplied risk rule, including for model proposals.",
    )
