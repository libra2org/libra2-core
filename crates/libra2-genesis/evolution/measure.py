"""Replay every recorded attempt. The pilot, trials and crossover stay separate."""

from clocks import cost, root, reg
from network import audit, load, put, R
from review import record
from pathlib import Path
import sys, subprocess as sp, random, math
from statistics import mean


def q(values, p):
    return sorted(values)[math.ceil(p * len(values)) - 1]


def verify(i, arm, deep):
    row = load(root / f"{i}-{arm}.json")
    assert row["block"] == i and row["arm"] == arm
    if row.get("failed"):
        return dict(row, lower_bound=cost(row.get("seconds", 0), 0, 0, 0))
    folder = R / row["folder"]
    assert folder.parent.resolve() == R.resolve() and not folder.is_symlink()
    if arm == "prior":
        sp.run(
            [
                sys.executable,
                "-B",
                "-c",
                """from network import R,load,inspect,audit
import sys
m=load(R/'timings'/sys.argv[1])
b=(inspect if int(sys.argv[2]) else audit)(R/m['folder'])
assert m['balances']==b['cash'] and b['escrow']==0 and m['on']==4 and len(b['jobs'])==4 and all(t['phase']=='paid' for t in b['jobs'])
""",
                f"{i}-{arm}.json",
                str(int(deep)),
            ],
            cwd=Path(__file__).resolve().parent.parent / "enterprise",
            check=True,
        )
    else:
        b = audit(folder)
        assert sum(b["cash"]) == 300 and b["escrow"] == 0
        local = load(folder / "local.json")
        assert len(local) == (4 if arm == "local" else 0)
        assert len(local) + len(b["jobs"]) == row["orders"] == 4
        assert all(t["phase"] == "paid" for t in b["jobs"])
        assert b["closed"] == int(arm == "standing")
        assert (
            len(row["latencies"]) == 2
            and sum(row["latencies"]) <= row["seconds"] + 0.001
        )
    proof = load(folder / "proof.json")[0]
    events = proof["events"]
    ts = load(folder / "times.json")
    gas = sum(e.get("gas", 0) for e in events)
    sigs = sum(len(e["packet"][1]) + len(e.get("replicas", {})) for e in events)
    escrow = sum(t["escrow"] * (u["end"] - t["end"]) / 1000 for t, u in zip(ts, ts[1:]))
    assert all(a["end"] < b["end"] for a, b in zip(ts, ts[1:]))
    assert len(ts) == len(events) and all(
        t["revision"] == e["revision"] and t["escrow"] == e["book"]["escrow"]
        for t, e in zip(ts, events)
    )
    assert (
        gas == row["gas"]
        and sigs == row["signatures"]
        and escrow == 4 * row["capital_per"]
    )
    assert abs(cost(row["full_seconds"], gas, escrow, sigs) - row["cost"]) < 1e-7
    assert (
        abs(row["full_seconds"] - row["setup"] - row["seconds"] - row["verification"])
        < 1e-6
    )
    assert sum(t["approval_ms"] for t in ts) == row["approval"]
    metrics = {k: sum(t[k] for t in ts) for k in ["submit_ms", "finality_ms"]}
    for op in ("form", "wind", "close"):
        metrics[op + "_ms"] = sum(
            t["approval_ms"] + t["submit_ms"] + t["finality_ms"]
            for t in ts
            if t["stage"] == op
        )
    latencies = row["latencies"] if arm != "prior" else [row["first"], *row["steady"]]
    return dict(
        row,
        **metrics,
        window_first=latencies[0],
        window_later=mean(latencies[1:]),
        transactions=len(ts),
    )


def summary(group):
    keys = "load setup seconds full_seconds approval capital_per cost signatures gas verification submit_ms finality_ms window_first window_later form_ms wind_ms close_ms transactions".split()
    return dict(
        means={k: mean(r[k] for r in group) for k in keys},
        p95=q([x["seconds"] for x in group], 0.95),
        n=len(group),
    )


def main(deep=False):
    blocks = [
        {arm: verify(i, arm, deep) for arm in names}
        for i, names in enumerate(
            reg["plan"][:1] if "pilot" in sys.argv else reg["plan"]
        )
    ]
    pilot = blocks[0]
    rates = load(R / "science-rates.json")
    for arm in ("individual", "batch", "standing", "direct", "replicated"):
        assert rates["native" if arm == "individual" else arm] == max(
            1, round(100 * pilot[arm]["cost"] / 4)
        )
    if "pilot" in sys.argv:
        return
    complete = [
        i
        for i, b in enumerate(blocks)
        if i and not any(row.get("failed") for row in b.values())
    ]
    bad = [r for b in blocks[1:] for r in b.values() if r.get("failed")]
    means = (
        {arm: summary([blocks[i][arm] for i in complete]) for arm in pilot}
        if complete
        else {}
    )

    def pct(samples, a, b, metric):
        def score(arm):
            if metric == "p95":
                return q([blocks[i][arm]["seconds"] for i in samples], 0.95)
            return mean(
                blocks[i][arm][metric]
                - (blocks[i]["direct"]["cost"] if metric == "cost" else 0)
                for i in samples
            )

        base = score(b)
        if base > 0:
            return 100 * (1 - score(a) / base)

    estimates = {}
    if complete:
        rng = random.Random(900)
        draws = [rng.choices(complete, k=len(complete)) for _ in range(3000)]
        for arm in ("batch", "standing"):
            estimates[arm] = {}
            for m in ("approval", "p95", "cost", "capital_per"):
                boot = [
                    r for d in draws if (r := pct(d, arm, "individual", m)) is not None
                ]
                estimates[arm][m] = dict(
                    reduction_pct=pct(complete, arm, "individual", m),
                    descriptive_95=[q(boot, 0.025), q(boot, 0.975)] if boot else None,
                    defined=len(boot),
                )
    result = dict(
        pilot=pilot,
        blocks=blocks[1:],
        complete=complete,
        failed=bad,
        planned=sum(map(len, blocks[1:])),
        cost_floor=sum(
            x["lower_bound"] if x.get("failed") else x["cost"]
            for b in blocks[1:]
            for x in b.values()
        ),
        means=means,
        vs_individual=estimates,
        matched=load(R / "matched/report.json"),
        scope="Single busy Mac. Paired complete blocks only. Pilot excluded. Failed attempts charged at least observed time, not scored as completions. Seconds cover four orders, first and later windows each cover two IX orders or one VIII order. Approval, submission and finality are milliseconds for all stages. Cost reduction subtracts the signed direct control. P95 is nearest rank. Bootstrap over intact blocks is exploratory. The prior arm includes a supplier fault and different demands. Use only the supplementary crossover for cross-version comparisons.",
        qualification="INCONCLUSIVE",
    )
    record("performance", result)
    print("Timing blocks", complete, "failed", len(bad))


if __name__ == "__main__":
    main("deep" in sys.argv)
