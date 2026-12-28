"""Fail closed on missing registry entries, altered projections and reused roots."""

import math, statistics as st
from collections import defaultdict
from pathlib import Path
from campaign import registry
from uncertainty import projection, FAULTS
from runtime import R, inspect, put, sys, load
from check import audit
from worlds import CASES, ARMS, release
from allocation import plan
from account import account


def quantile(xs, p):
    return sorted(xs)[math.ceil(len(xs) * p) - 1] if xs else None


def summarize(xs):
    lat = sum([r["latency"] for r in xs], [])
    cal = sum([r["brier"] for r in xs], [])
    total = lambda k: sum(r[k] for r in xs)
    n = total("released")
    return dict(
        worlds=len(xs),
        released=n,
        on=total("on"),
        applied=total("applied"),
        old=total("old") / n,
        full=total("full") / n,
        overhead=sum(sum(r["parts"].values()) for r in xs) / n,
        p50=quantile(lat, 0.5),
        p95=quantile(lat, 0.95),
        capital=total("capital") / total("on") if total("on") else None,
        benefit=total("benefit"),
        penalty=total("penalty"),
        options=total("options"),
        held=total("held"),
        wasted=total("wasted"),
        missed=total("missed"),
        regret=total("regret"),
        exercised=len(cal),
        brier=st.mean(cal) if cal else None,
        worst=min(r["full"] / 30 for r in xs),
        approval=total("approval"),
        settle=total("settle"),
        gas=total("gas"),
        restart=total("restart"),
        participants=[sum(x) for x in zip(*(r["participants"] for r in xs))],
        parts={k: sum(r["parts"][k] for r in xs) for k in xs[0]["parts"]},
    )


def interval(x):
    m = st.mean(x)
    width = 4.5 * st.stdev(x) / math.sqrt(len(x))
    return [m, m - width, m + width]


def report(deep=False):
    p, seeds = registry()
    roots = set()
    db = revs = native = 0

    def reconcile(folder):
        nonlocal db, revs, native
        k = load(folder / "pin.json")
        assert k not in roots, "duplicate evidence root"
        roots.add(k)
        b = inspect(folder) if deep else audit(folder)
        if load(folder / "deployment.json")["anchor"]["chain"] == 4:
            native += 1
            db += 7
            revs += b["rev"]
        return b

    forks = load(R / "native-forks.json")
    assert set(forks) == set(FAULTS)
    streams = {}
    common = []
    for name, label in forks.items():
        d = R / label
        b = reconcile(d)
        streams[name] = projection(d)
        q = load(d / "inquiries.json")
        assert q["remaining"] + len(q["calls"]) == 12 and 0 <= q["remaining"] <= 12
        assert all(
            r[0] >= 3
            and r[1] in ("receipt", "observe", "fence")
            and r[2] in ("unavailable", "finish_B", "finish_C", "handoff", "expire_cut")
            for r in q["calls"]
        )
        events = load(d / "proof.json")[0]["events"]
        actual = [
            [e["book"]["tick"], e["packet"][0][4]]
            for e in events
            if e["book"]["tick"] >= 3
            and e["packet"][0][4] in ("finish_B", "finish_C", "handoff", "expire_cut")
        ]
        assert actual == [[r[0], r[2]] for r in q["calls"] if r[2] != "unavailable"]
        common.append(
            [
                [
                    e["book"]["tick"],
                    e["packet"][0][4],
                    e["packet"][0][5],
                    e["book"]["cash"],
                    e["escrow"],
                ]
                for e in events[:7]
            ]
        )
    assert all(x == common[0] for x in common)
    assert streams == load(R / "native-projection.json")
    if (R / "partition.json").exists():
        reconcile(R / load(R / "partition.json"))
    groups = defaultdict(list)
    seen = {}
    retries = []
    prior = load(R / "attempts.json") if (R / "attempts.json").exists() else {}
    nativeplan = {}
    counter = []
    failures = set()
    plots = {}
    for idx, row in enumerate(p["registry"]):
        case, i, arm, kind, opt = row
        entry = load(R / f"arm-{idx}.json")
        assert entry["row"] == row and entry["attempt"] in (0, 1)
        folder = R / entry["folder"]
        assert folder.parent == R and not folder.is_symlink()
        reconcile(folder)
        cfg = load(folder / "deployment.json")
        assert (
            "native" if cfg["anchor"]["chain"] == 4 else cfg["anchor"]["mechanism"]
        ) == kind
        world = release(seeds[case + str(i)], case)
        raw = account(folder, world)
        assert raw == entry["values"], "altered metrics"
        cash = [240, 30, 15, 15]
        for fr in load(folder / "windows.json"):
            spec = p["nominee"] if arm == "adaptive" else arm
            assert fr["proposal"] == plan(
                fr["tick"],
                fr["jobs"],
                [x[0] for x in fr["bids"]],
                fr["history"],
                spec,
                cash,
            )
            cash = fr["cash"]
        raw["gas"] = sum(
            e.get("gas", 0) for e in load(folder / "proof.json")[0]["events"]
        )
        raw["restart"] = 0
        if entry["attempt"]:
            path = R / f"failure-{idx}-0.json"
            err = load(path)
            assert err["row"] == row and err["start"] < err["end"]
            failures.add(path.name)
            raw["restart"] = 0.08 * (err["end"] - err["start"]) / 1e9
            incident = prior[path.name]
            assert abs(incident["wall"] * 0.08 - raw["restart"]) < 0.0001
            additional = (
                incident["storage"] * 1e-9 + incident.get("unit_seconds", 0) * 0.001
            )
            raw["parts"]["storage"] += incident["storage"] * 1e-9
            raw["parts"]["capital"] += incident.get("unit_seconds", 0) * 0.001
            raw["system"] -= raw["restart"] + additional
            raw["full"] -= raw["restart"] + additional
            raw["parts"]["time"] += raw["restart"]
            retries.append(dict(idx=idx, row=row, seconds=raw["restart"] / 0.08))
        seen[tuple(row)] = raw
        if kind == "direct":
            groups[case + "/" + arm].append(raw)
        if i == 0 and (kind != "direct" or arm == "fixed"):
            label = f"{case}/{kind}/{arm}/{opt}"
            nativeplan[label] = summarize([raw])
            if arm == "fixed":
                matched = seen[case, i, arm, "direct", 3]
                assert [t["terms"] for t in raw["trace"]] == [
                    t["terms"] for t in matched["trace"]
                ]
                if kind == "native":
                    counter.append(
                        dict(
                            label=label,
                            extra=(
                                (matched["old"] - raw["old"]) / raw["on"]
                                if raw["on"] == matched["on"] and raw["on"]
                                else None
                            ),
                            on=[matched["on"], raw["on"]],
                            overhead=[
                                sum(z["parts"].values()) / 30 for z in [matched, raw]
                            ],
                        )
                    )
        if (
            case == "reversal"
            and i == 0
            and kind == "direct"
            and arm in ("adaptive", "fixed")
        ):
            details = []
            for w, x in enumerate(world):
                fails = [f for f in x["hidden"].values() if f[0]]
                details.append(
                    dict(
                        n=len(fails),
                        available=[sum(not f[k] for f in fails) for k in [1, 2]],
                        reserved=raw["trace"][w]["options"],
                        estimates=raw["trace"][w]["prob"][1:],
                        rescued=sum(
                            z["w"] == w and z["verified"] > 1 for z in raw["decisions"]
                        ),
                    )
                )
            plots[arm] = details
    assert failures == set(prior) == {f.name for f in R.glob("failure-*.json")}
    assert len(seen) == len(p["registry"]) == len(list(R.glob("arm-*.json")))
    comparisons = {}
    for case in CASES:
        a, f = groups[case + "/adaptive"], groups[case + "/fixed"]
        assert len(a) == len(f) == 10
        comparisons[case] = {
            k: interval([(y[k] - x[k]) / 30 for x, y in zip(f, a)])
            for k in ["full", "on"]
        }
    decisions = (
        all(x["full"][1] > 0.5 and x["on"][1] > -0.03 for x in comparisons.values())
        and not retries
    )
    return dict(
        attempts=prior,
        deployments=len(roots),
        native=native,
        databases=db,
        native_revisions=revs,
        unique=900,
        registry=len(seen),
        evaluations=len(seen) * 30,
        retries=retries,
        groups={k: summarize(v) for k, v in groups.items()},
        comparisons=comparisons,
        live=nativeplan,
        counter=counter,
        plots=plots,
        learning="eligible for review" if decisions else "no promotion",
    )


if __name__ == "__main__":
    result = report("--deep" in sys.argv)
    if (R / "study.json").exists():
        assert result == load(R / "study.json")
    else:
        put(R / "study.json", result)
    print(
        {
            k: v
            for k, v in result.items()
            if k not in ("groups", "comparisons", "live", "counter", "plots")
        }
    )
