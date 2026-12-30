"""Blind, prospective pricing of a binding inspection. Only public features enter inference."""

from common import *
import random, statistics as stats

sys.path.insert(0, str(HERE.parent / "exchange"))
from skills import infer, MODELS

R = Path(os.environ["R"])


def cases(seed, count):
    r = random.Random(seed)
    for _ in range(count):
        signal = r.choice([5, 15, 30, 50, 75])
        x = dict(
            risk=signal,
            profit=r.randint(8, 64),
            loss=r.randint(10, 98),
            price=r.randint(1, 16),
            budget=16,
        )
        yield x, r.randrange(100) < signal


def best(x, r):
    p, l = x["profit"], x["loss"]
    values = [(1 - r) * p - r * l, 0, (1 - r) * p - x["price"]]
    return values.index(max(values))


def trial():
    priors = {i: [] for i in [5, 15, 30, 50, 75]}
    for x, y in cases(16041, 800):
        priors[x["risk"]].append(y)
    schema = dict(
        type="object",
        additionalProperties=False,
        required=["choice"],
        properties=dict(choice=dict(type="integer", minimum=0, maximum=2)),
    )
    rows = []
    results = {}
    for model in MODELS:
        block = []
        for x, bad in cases(16043, 48):
            before = best(dict(x, price=1000), x["risk"] / 100)
            opt = best(x, x["risk"] / 100)
            pred = best(x, stats.mean(priors[x["risk"]]))
            prompt = (
                "Choose one action maximizing expected net gain. Risk is failure percent. 0 act (profit if success, minus loss if failure), 1 refuse (zero), 2 pay price for binding inspection then act only on success. No other actions. "
                + json.dumps(x)
            )
            start = time.monotonic()
            tokens = 0
            err = None
            try:
                plan, tokens = infer(model, prompt, schema)
                k = plan["choice"]
                require(type(k) == int and k in (0, 1, 2) and set(plan) == {"choice"})
            except Exception as exc:
                err = str(exc)[:100]
                k = 1
            seconds = time.monotonic() - start
            if seconds > 32:
                err = "timeout"
                k = 1
            fee = round(seconds + tokens * 0.001, 4)
            raw = -x["loss"] if bad else x["profit"]
            action = dict(
                immediate=0,
                all=2,
                fixed=2 if 15 <= x["risk"] <= 50 else before,
                optimal=opt,
                statistical=pred,
                language=k,
                hybrid=k if k == opt else opt,
                oracle=int(bad),
            )
            scores = {}
            items = {}
            for name, a in action.items():
                spend = x["price"] if a == 2 else 0
                after = int(bad) if a == 2 else a
                compute = fee if name in ("language", "hybrid") else 0
                score = round((0 if after else raw) - spend - compute, 4)
                scores[name] = score
                items[name] = dict(
                    before=before,
                    choice=a,
                    after=after,
                    cost=spend,
                    avoided=x["loss"] if bad and before == 0 and after else 0,
                    unnecessary=spend if after == before else 0,
                    compute=compute,
                    net=score,
                    delta=round(score - raw, 4),
                )
            rows.append(
                dict(
                    model=model,
                    features=x,
                    outcome=raw,
                    tokens=tokens,
                    seconds=seconds,
                    error=err,
                    decisions=items,
                )
            )
            block.append(scores)
        diff = [q["hybrid"] - q["optimal"] for q in block]
        mu = stats.mean(diff)
        se = 2.74 * stats.stdev(diff) / len(diff) ** 0.5
        results[model] = dict(
            means={k: round(stats.mean(q[k] for q in block), 4) for k in block[0]},
            hybridCI=[round(mu - se, 4), round(mu + se, 4)],
            failed=sum(r["error"] != None for r in rows if r["model"] == model),
        )
        print(model, results[model], flush=True)
    save(R / "information.json", dict(results=results, rows=rows))


if __name__ == "__main__":
    trial()
