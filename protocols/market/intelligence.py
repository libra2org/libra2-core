"""One-step prospective panel. The only model inputs are technical notices."""

from common import *
import math, random, statistics as st

sys.path.insert(0, str(HERE.parent / "exchange"))
from skills import infer, MODELS

R = Path(os.environ["R"])
schema = dict(
    type="object",
    properties={
        x: dict(type="integer", minimum=1, maximum=99) for x in ["demand", "shortage"]
    },
    required=["demand", "shortage"],
)


def forecast(m, notice):
    t = time.monotonic()
    try:
        x, n = infer(
            m,
            "Estimate percent probability of customer demand and a supplier shortage next shift (1 to 99). "
            + notice,
            schema,
        )
        assert all(type(x[k]) == int and 1 <= x[k] <= 99 for k in schema["required"])
        return dict(
            model=m,
            forecast=[x[k] / 100 for k in schema["required"]],
            tokens=n,
            ms=round((time.monotonic() - t) * 1000),
        )
    except Exception as e:
        return dict(model=m, missing=type(e).__name__)


def choose(q, policy="opt"):
    p, z = q
    u = {
        "abstain": 0,
        "wait": p * (1 - z) * 160000,
        "option": p * 180000 - 35000,
        "bind": p * 500000 - 300000,
    }
    return max(u, key=u.get) if policy == "opt" else policy


def value(a, d, z):
    return dict(
        abstain=0,
        wait=d * (1 - z) * 160000,
        option=d * 180000 - 35000,
        bind=d * 500000 - 300000,
    )[a]


def average(xs):
    return [st.mean(col) for col in zip(*xs)]


def main():
    g = random.SystemRandom()
    history = []
    rows = []
    smooth = [0.5, 0.5]
    with (R / "frozen.ndjson").open("x") as file:
        for t in range(24):
            # Independent observations. The conditional data generator differs
            # from every forecasting rule and is sampled after the write barrier.
            tender, service = [g.choice([0, 1]) for _ in range(2)]
            text = (
                "Inspection passed and a customer requested dispatch."
                if tender
                else "Client has deferred a nonessential prototype."
            ) + (
                " One spindle awaiting maintenance and queue full."
                if service
                else "Two shifts free after maintenance."
            )
            panel = [forecast(m, text) for m in MODELS]
            preds = dict(
                none=[0.5, 0.5],
                mean=average(history or [smooth]),
                moving=average(history[-4:] or [smooth]),
                ewma=smooth,
            )
            for m in panel:
                if "forecast" in m:
                    preds[m["model"]] = m["forecast"]
            # Beta posterior with structured context, marginalizing other features.
            structured = []
            for k, v in enumerate([tender, service]):
                obs = [row["y"][k] for row in rows if row["features"][k] == v]
                structured.append(((3 if v else 1) + sum(obs)) / (4 + len(obs)))
            preds["structured"] = structured
            if all("forecast" in m for m in panel):
                preds["hybrid"] = average(
                    [structured, structured] + [m["forecast"] for m in panel]
                )
            views = {
                k: dict(
                    volume=2 * p,
                    complex=p * 0.65,
                    available=1 - z,
                    cost=200000 + z * 60000,
                    delay=1 + 4 * z,
                    congestion=z * 0.8,
                    continuation=0.5 + p * 0.4,
                    shortage=z,
                    missed=p * z * 160000,
                    nonrenewal=0.5 - p * 0.4,
                    sd=[math.sqrt(x * (1 - x)) for x in [p, z]],
                )
                for k, (p, z) in preds.items()
            }
            row = dict(
                t=t,
                horizon=1,
                features=[tender, service],
                notice=text,
                panel=panel,
                prob=preds,
                derived=views,
                action={k: choose(v) for k, v in preds.items()},
            )
            file.write(json.dumps(row) + "\n")
            file.flush()
            os.fsync(file.fileno())
            y = [
                int(g.random() < (0.82 if tender else 0.23)),
                int(g.random() < (0.73 if service else 0.18)),
            ]
            row["y"] = y
            rows.append(row)
            history.append(y)
            smooth = [0.7 * a + 0.3 * b for a, b in zip(smooth, y)]
            with (R / "draws.ndjson").open("a") as f:
                f.write(json.dumps(y) + "\n")
            print(t, [x.get("missing", x.get("tokens")) for x in panel], flush=True)
    scores = {}
    for k in [
        "none",
        "mean",
        "moving",
        "ewma",
        "structured",
        *MODELS,
        "hybrid",
        "oracle",
    ]:
        data = [
            (row, row["y"] if k == "oracle" else row["prob"][k])
            for row in rows
            if k == "oracle" or k in row["prob"]
        ]
        if not data:
            continue
        pairs = [(p, x) for r, q in data for p, x in zip(q, r["y"])]
        gains = []
        regret = []
        unused = missed = tokens = ms = 0
        for r, q in data:
            y = r["y"]
            a = choose(q)
            gross = value(a, *y)
            effort = [m for m in r["panel"] if k in ("hybrid", m["model"])]
            cost = sum(m["tokens"] for m in effort)
            tokens += cost
            ms += sum(m["ms"] for m in effort)
            gains.append(gross - cost * 10 - 500)
            regret.append(value(choose(y), *y) - gross)
            unused += 35000 * int(a == "option" and not y[0])
            missed += 160000 * int(a == "wait" and all(y))
        scores[k] = dict(
            n=len(data),
            calibration=st.mean(p - x for p, x in pairs),
            brier=st.mean((p - x) ** 2 for p, x in pairs),
            logloss=-st.mean(math.log(max(1e-9, p if x else 1 - p)) for p, x in pairs),
            median_pinball=st.mean(abs(q[0] - r["y"][0]) for r, q in data),
            stability=st.mean(
                [abs(a[1][0] - b[1][0]) for a, b in zip(data, data[1:])] or [0]
            ),
            net=st.mean(gains),
            regret=st.mean(regret),
            tokens=tokens,
            ms=ms,
            unused=unused,
            missed=missed,
        )
    save(
        R / "intelligence.json",
        dict(
            rows=rows,
            scores=scores,
            policies={
                a: st.mean(
                    value(choose(r["prob"]["structured"], a), *r["y"]) for r in rows
                )
                for a in ["wait", "bind", "option", "abstain", "opt"]
            },
            costs="Modeled units per period, 500 per observation plus 10 per output token. Derived dimensions exploratory. Only demand and shortage scored.",
            promoted=False,
        ),
    )


if __name__ == "__main__":
    main()
