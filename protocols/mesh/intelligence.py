"""Local, advisory graph proposals. An order, group width and route define a DAG."""

from common import *
import random, statistics as st, itertools, math

sys.path.insert(0, str(HERE.parent / "exchange"))
from skills import infer, MODELS

R = Path(os.environ["R"])


def draw(seed, n):
    rng = random.Random(seed)
    for _ in range(n):
        yield dict(
            length=[rng.randrange(23, 76) for _ in range(4)],
            due=[rng.randrange(17, 52) for _ in range(4)],
            duration=[rng.randrange(3, 11) for _ in range(4)],
            grade=[rng.randrange(2) for _ in range(4)],
            risk=rng.choice([10, 25, 40]),
            budget=750,
        ), rng.random()


def graph(x, q):
    require(
        set(q) == {"order", "width", "route"}
        and len(q["order"]) == 4
        and sorted(q["order"]) == list(range(4))
    )
    require(
        all(type(i) is int for i in q["order"] + [q["width"], q["route"]])
        and q["width"] in [1, 2, 4]
        and q["route"] in [0, 1]
    )
    groups = [q["order"][i : i + q["width"]] for i in range(0, 4, q["width"])]
    bins = []
    clock = [0, 0]
    trace = []
    cost = 0
    for group in groups:
        for i in group:
            size = x["length"][i] + 1
            b = next(
                (
                    j
                    for j, (color, left) in enumerate(bins)
                    if color == x["grade"][i]
                    and left >= size
                    and any(w["bar"] == j and w["id"] in group for w in trace)
                ),
                len(bins),
            )
            if b == len(bins):
                bins.append([x["grade"][i], 100])
                cost += 104
            bins[b][1] -= size
            machine = min(range(2), key=lambda j: clock[j]) if q["route"] else i % 2
            clock[machine] += x["duration"][i] + q["width"] - 1
            if clock[machine] > x["due"][i]:
                return None
            trace.append(dict(id=i, bar=b, machine=machine, end=clock[machine]))
        cost += 29 + q["route"] * 14
    if cost > x["budget"]:
        return None
    # Independent reconstruction of inventory, queue order and deadline.
    for i, (color, left) in enumerate(bins):
        ids = [a["id"] for a in trace if a["bar"] == i]
        require(
            {x["grade"][j] for j in ids} == {color}
            and left >= 0
            and left + sum(x["length"][j] + 1 for j in ids) == 100
        )
    for m in range(2):
        end = 0
        for a in trace:
            if a["machine"] == m:
                j = a["id"]
                end += x["duration"][j] + q["width"] - 1
                require(end == a["end"] <= x["due"][j])
    return dict(
        proposal=q,
        stages=trace,
        cost=cost,
        exposure=25 * q["width"] + q["route"] * 12,
        elapsed=max(clock),
    )


def value(z, risk):
    return 0 if not z else 750 - z["cost"] - z["elapsed"] - risk * z["exposure"]


def run():
    options = [
        dict(order=list(p), width=w, route=r)
        for p in itertools.permutations(range(4))
        for w in [1, 2, 4]
        for r in range(2)
    ]
    priors = {r: [] for r in [10, 25, 40]}
    for x, z in draw(17002, 800):
        priors[x["risk"]].append(z < x["risk"] / 100)
    schema = dict(
        type="object",
        properties=dict(
            order=dict(
                type="array",
                items=dict(type="integer", minimum=0, maximum=3),
                minItems=4,
                maxItems=4,
            ),
            width=dict(type="integer", enum=[1, 2, 4]),
            route=dict(type="integer", enum=[0, 1]),
        ),
        required=["order", "width", "route"],
        additionalProperties=False,
    )
    rows = []
    results = {}
    for model in MODELS:
        group = []
        for x, shock in draw(17004, 24):
            p = x["risk"] / 100
            t = time.monotonic()
            valid = [graph(x, q) for q in options]
            search = time.monotonic() - t

            def best(g, r=p):
                return max([None, *g], key=lambda a: value(a, r))

            seed = valid[:12]
            optimum = best(valid)
            prompt = (
                "Propose a production DAG for maximum margin. Permute IDs 0..3 in order. Share 100-unit bars within consecutive groups of width 1,2 or 4. Same grade only, kerf 1. Bar costs 104. Each group costs 29. Route 0 uses ID modulo 2, route 1 earliest machine for 14 more. Duration plus width minus one per job. Never miss due times. Risk percent of losing 25 per width. "
                + json.dumps(x)
            )
            start = time.monotonic()
            tokens = 0
            answer = None
            status = "invalid"
            item = None
            try:
                answer, tokens = infer(model, prompt, schema)
                item = graph(x, answer)
                status = (
                    "infeasible"
                    if not item
                    else (
                        "duplicate"
                        if item in seed
                        else (
                            "useful"
                            if value(item, p) > value(best(seed), p)
                            else "rejected"
                        )
                    )
                )
            except Exception as e:
                status = "invalid"
            elapsed = time.monotonic() - start
            if elapsed > 32:
                item = None
                status = "timeout"
            charge = elapsed + tokens * 0.001
            choice = dict(
                isolated=best([z for z, q in zip(valid, options) if q["width"] == 1]),
                shared=best(seed),
                central=optimum,
                distributed=best(valid[:48]),
                statistical=best(valid, st.mean(priors[x["risk"]])),
                language=item,
                hybrid=best(seed + [item]),
                extra_search=best(valid),
                oracle=best(valid, int(shock < p)),
            )
            scores = {
                k: round(
                    value(z, int(shock < p))
                    - (charge if k in ["language", "hybrid"] else search),
                    5,
                )
                for k, z in choice.items()
            }
            group.append(scores)
            rows.append(
                dict(
                    model=model,
                    input=x,
                    shock=shock < p,
                    proposal=answer,
                    status=status,
                    inferenceSeconds=elapsed,
                    deterministicSeconds=search,
                    tokens=tokens,
                    scores=scores,
                    graphs=choice,
                )
            )
        delta = [a["hybrid"] - a["extra_search"] for a in group]
        mean = st.mean(delta)
        e = 2.81 * st.stdev(delta) / math.sqrt(len(delta))
        results[model] = dict(
            means={k: round(st.mean(z[k] for z in group), 4) for k in group[0]},
            interval=[mean - e, mean + e],
            classification={
                s: sum(row["status"] == s for row in rows if row["model"] == model)
                for s in [
                    "invalid",
                    "infeasible",
                    "duplicate",
                    "rejected",
                    "useful",
                    "timeout",
                ]
            },
        )
        print(model, results[model], flush=True)
    save(R / "intelligence.json", dict(results=results, rows=rows))


if __name__ == "__main__":
    run()
