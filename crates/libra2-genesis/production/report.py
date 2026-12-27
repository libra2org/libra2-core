"""Read-only production evidence and seed-level paired contrasts."""

from pathlib import Path
from statistics import mean, stdev
from math import sin, cos, pi, sqrt
import json, sys, os, html
from replay import read, verify
from contract import put


def critical(n, tests):
    # Integrate the Student density after x=sqrt(df)*tan(theta).
    df = n - 1

    def area(x):
        h = (pi / 2 - x) / 2048
        return h * sum(cos(x + (i + 0.5) * h) ** (df - 1) for i in range(2048))

    a, b = 0, pi / 2
    tail = area(0) * 0.05 / tests
    for _ in range(48):
        mid = (a + b) / 2
        if area(mid) > tail:
            a = mid
        else:
            b = mid
    return sqrt(df) * sin(b) / cos(b)


def paired(xs, k):
    m = mean(xs)
    e = k * stdev(xs) / sqrt(len(xs))
    return [round(v, 4) for v in (m, m - e, m + e)]


def percentile(a, q):
    return sorted(a)[int(q * (len(a) - 1))]


def summarize(root):
    d = root / "study"
    proto = read(d / "protocol.json")
    n = proto["n"]
    k = critical(n, 8 * len(proto["scenarios"]))
    result = {}
    for case in proto["scenarios"]:
        scores = {}
        detail = {}
        for arm in proto["arms"]:
            rows = []
            for j in range(n):
                key = d / f"{case}-{j}-{arm}"
                b = read(key.with_suffix(".json"))
                overhead = 0
                b["native_ms"] = 0
                if arm in ("fixed", "learning"):
                    receipt = read(key.with_suffix(".receipt"))
                    b["native_ms"] = receipt["ms"]
                    overhead = 0.001 * receipt["ms"] + 0.0001 * receipt["gas"]
                    b["net"][0] -= overhead
                b["score"] -= overhead / 30
                b["cost"] += overhead
                rows.append(b)
            scores[arm] = [v["score"] for v in rows]
            ms = [x for v in rows for x in v["latency_ms"]]
            r = {
                f: mean(v[f] for v in rows)
                for f in [
                    "score",
                    "value",
                    "sheets",
                    "material_area",
                    "waste_area",
                    "delay",
                    "cost",
                    "cpu_ms",
                    "peak_rss",
                    "native_ms",
                    "shadow_ms",
                    "stockouts",
                    "utilization",
                    "concentration",
                    "retries",
                ]
            }
            r.update(
                net=[mean(v["net"][i] for v in rows) for i in range(3)],
                completion=sum(v["units"] for v in rows) / (30 * n),
                rejection=1 - sum(v["units"] for v in rows) / (30 * n),
                late=sum(q["late"] for v in rows for q in v["decisions"]),
                p50=percentile(ms, 0.5),
                p95=percentile(ms, 0.95),
                regret=sum(
                    max([0] + q["top"])
                    for v in rows
                    for q in v["decisions"]
                    if not q["accepted"]
                )
                / (n * 30),
            )
            detail[arm] = r
        best = max(proto["arms"][:3], key=lambda arm: mean(scores[arm]))
        compare = lambda x, y: paired([a - b for a, b in zip(scores[x], scores[y])], k)
        effects = {
            "pooling": compare("direct", "solo"),
            "peer": compare("peer", "direct"),
            "native": compare("fixed", "peer"),
            "learning": compare("learning", "fixed"),
        }
        for arm in ("fixed", "learning"):
            effects[arm + " vs best"] = compare(arm, best)
        # Extra per-demand trust benefit needed to cover the observed difference.
        result[case] = dict(
            best=best,
            arms=detail,
            paired=effects,
            break_even={
                a: max(0, -effects[a + " vs best"][0]) for a in ("fixed", "learning")
            },
        )
    for a in proto["arms"]:
        delta = []
        for j in range(n):
            observed = read(d / f"failure-{j}-{a}.json")
            # The no-shock counterfactual reuses the exact same generator seed,
            # queues and prices rather than substituting complementary demand.
            from study import simulate

            sample = d / f"counterfactual-{j}-{a}.json"
            no = (
                read(sample)
                if sample.exists()
                else simulate(
                    "unshocked",
                    "test" + str(j),
                    a,
                    a == "learning" and min(proto["validation"]["failure"]) > 0,
                )
            )
            assert no["jobs"] == read(d / f"failure-{j}-{a}.json")["jobs"]
            if not sample.exists():
                put(sample, no)
            delta.append(observed["units"] - no["units"])
        result["failure"]["arms"][a]["recovery_difference_orders"] = paired(delta, k)
    put(root / "results.json", result)
    for c, v in result.items():
        print(
            c,
            v["best"],
            *[round(row["score"], 2) for row in v["arms"].values()],
            v["paired"]["learning vs best"],
        )


def render(root):
    evidence = {}
    for case in ["demo", "loss", "unused", "silent", "rolling", "split", "withdraw"]:
        runs = sorted(root.glob("joint-" + case + "-*/proof.json"))
        if not runs:
            continue
        d = runs[-1].parent
        verify(d)
        proof = read(runs[-1])[0]
        frames = []
        for event in proof["events"]:
            b = event["book"]
            frames.append(
                dict(
                    rev=b["rev"],
                    op=next(iter(event["packet"][0][6])),
                    terms=event["packet"][0][6],
                    cash=b["cash"],
                    hold=b["escrow"],
                    active=b["active"],
                    inventory=b["inventory"],
                    hash=event["hash"],
                    version=event["version"],
                    time=event["time_us"],
                )
            )
        evidence[case] = dict(
            run=d.name,
            frames=frames,
            plans=[read(p) for p in sorted(d.glob("s0-plan-*.report"))],
            controls=[
                e
                for e in read(d / "events.json")
                if e["event"] in ["controls", "stopped", "observer_loss"]
            ],
        )
    assert "demo" in evidence
    data = dict(
        trials=evidence,
        study=read(root / "results.json") if (root / "results.json").exists() else {},
    )
    page = Path(__file__).with_name("observatory.html").read_text()
    output = root / "observatory.html"
    output.write_text(
        page.replace("__DATA__", json.dumps(data).replace("<", r"\u003c"))
    )
    print(output)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("checks required")
    root = Path(os.environ["R"])
    if "study" in sys.argv:
        summarize(root)
    render(root)
