"""Aggregate by independent deployment. Retain failed cells and label reruns."""

import json
from pathlib import Path
from statistics import mean, stdev
from math import sqrt
import os

R = Path(os.environ["R"])
METRICS = (
    "tps",
    "p50",
    "p95",
    "p99",
    "gas",
    "cpu",
    "timeouts",
    "common",
    "lock",
    "hhi",
    "shortened",
)


def data(path):
    return json.loads(path.read_bytes())


def compare(pairs):
    if not pairs:
        return None
    values = [row["tps"] - stock["tps"] for row, stock in pairs]
    n = len(values)
    if n > 3:
        raise ValueError("unexpected study size")
    # Two-sided Student t over paired deployments. Small n, descriptive only.
    radius = None if n < 2 else (12.706 if n == 2 else 4.303) * stdev(values) / sqrt(n)
    return dict(
        pairs=n,
        delta=mean(values),
        ci95=None if radius is None else [mean(values) - radius, mean(values) + radius],
    )


def score(rows):
    good = {(row["block"], row["mode"]): row for row in rows if not row["failed"]}
    report = {}
    for mode in sorted({r["mode"] for r in rows}):
        subset = [row for (block, m), row in good.items() if m == mode]
        pairs = [
            (r, good[r["block"], "native"])
            for r in subset
            if (r["block"], "native") in good
        ]
        report[mode] = dict(n=len(subset), vs_stock=compare(pairs))
        if subset:
            report[mode].update({k: mean(r[k] for r in subset) for k in METRICS})
    return report


def main():
    initial = [data(f) for f in sorted((R / "native-study").glob("*.json"))]
    assert len(initial) == 21
    supplemental = [
        data(f) for f in sorted((R / "native-supplementals").glob("*.json"))
    ]
    failures = [row for row in initial if row["failed"]]
    assert all(
        any(row["mode"] == s["mode"] and row["block"] == s["block"] for row in failures)
        for s in supplemental
    )
    rows = initial + supplemental
    for r in rows:
        if r["failed"]:
            continue
        folder = R / r["folder"]
        assert folder.parent == R and data(folder / "trial.json") == r
        receipts = data(folder / "receipts.json")
        assert len(receipts) == 12 and len({x["id"] for x in receipts}) == 12
        assert all(
            x["status"] == "FINALIZED" and x["count"] == i + 1
            for i, x in enumerate(receipts)
        )
        assert r["gas"] == sum(x["gas"] for x in receipts)
        assert r["common"] and not r["conflicts"]
    summary = dict(
        primary=score(initial),
        with_supplementals=score(rows),
        failures=failures,
        attempts=len(rows),
        completed=sum(r["completed"] for r in rows),
        earlier_interrupted_batch=[
            data(f) for f in sorted((R / "native-interruptions").glob("*.json"))
        ],
        units="Wall seconds through authenticated proof; sequential useful purchases/s. CPU seconds and timeout observations include startup and training.",
        qualified=False,
        reason="At most three matched deployments. Promotion requires at least 20 and no unresolved trial gaps.",
    )
    (R / "performance.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary["with_supplementals"], indent=2))


if __name__ == "__main__":
    main()
