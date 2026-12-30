"""Paired inference using complete independent histories. Native costs are never imputed."""

import math
from pathlib import Path
import statistics as st
import os
from channel import require, load, save

R = Path(os.environ["R"])
cfg = load(Path(__file__).with_name("prereg.json"))["model"]


def summary(values):
    n = len(values)
    se = st.stdev(values) / math.sqrt(n)
    avg = st.mean(values)
    return dict(
        n=n,
        mean=avg,
        ci=[avg - 2.74 * se, avg + 2.74 * se],
        mde80=3.59 * se,
        p05=sorted(values)[math.ceil(0.05 * n) - 1],
        losses=sum(x < 0 for x in values),
    )


def analyze():
    records = []
    labels = cfg["arms"]
    with (R / "histories.txt").open() as f:
        for i, line in enumerate(f):
            k, reg, *x = map(int, line.split())
            require(i == k and reg == i % cfg["regimes"] and len(x) == 7 * len(labels))
            row = [x[n : n + 7] for n in range(0, len(x), 7)]
            require(
                row[5] == row[7]
                and all(
                    v[1] + v[6] == cfg["periods"] and 0 <= v[4] <= 12000000 for v in row
                )
            )
            records.append(row)
    require(len(records) == cfg["trials"])

    def gap(rows, i, k):
        return summary([(a[i][0] - a[k][0]) / cfg["periods"] for a in rows])

    arms = {}
    for i, label in enumerate(labels):
        arms[label] = dict(
            total=[sum(a[i][j] for a in records) for j in range(7)],
            perPeriod=summary([a[i][0] / cfg["periods"] for a in records]),
            nativeMinus=gap(records, 5, i),
        )
    regimes = [gap(records[r::24], 5, 2) for r in range(24)]
    save(
        R / "economics.json",
        dict(
            unit="modeled units per period",
            periods=cfg["periods"],
            histories=len(records),
            fields="surplus orders failures entrantOrders remainingCapital fees refusals".split(),
            assumptions="Synthetic overhead 0/2k/69k/8k/19k/69k/69k/69k. No conversion to actual gas. Aggregate surplus excludes transfers.",
            arms=arms,
            entryByRegime=regimes,
            matchedControl=all(a[5] == a[7] for a in records),
        ),
    )


if __name__ == "__main__":
    analyze()
