"""Offline production checks, artifact export and matched solver comparison."""

import copy
import json
import os
import random
import statistics
import time
from pathlib import Path

from goods import (
    WIDTH,
    HEIGHT,
    request,
    layout,
    optimize,
    schedule,
    verify,
    consume,
    digest,
)
from goods_solver import direct, _slicing


def check(ok, name):
    if not ok:
        raise RuntimeError(name)


def refuse(fn, name):
    try:
        fn()
    except ValueError:
        return name
    raise RuntimeError("unexpected acceptance: " + name)


def negatives():
    req = request(0)
    job = schedule(req, layout(req))
    refusals = []
    for path, value in (
        (["version"], "prior"),
        (["order"], False),
        (["request_hash"], "unbound"),
        (["plan", "order"], 1),
        (["plan", "request_hash"], "old"),
        (["plan", "sheets"], 2),
        (["plan", "placements", 1, 2], 0),
        (["plan", "placements", 0, 2], -1),
        (["plan", "placements", 0, 3], 10),
        (["plan", "placements", 1, 0], 0),
        (["plan", "placements", 1, 4], 11),
        (["plan", "placements", 1, 5], 3.0),
        (["plan", "placements", 0, 1], 1),
        (["plan", "placements"], []),
        (["manifest", 0, 1], False),
        (["operations", 1, 0], 0),
        (["operations", 1, 1], -1),
        (["operations", 0, 3], 5),
        (["operations", 0, 4], 3),
        (["operations", 0, 5], 1),
        (["operations", 1, 4], 0),
        (["operations"], []),
        (["makespan"], 1),
        (["unapproved"], True),
    ):
        bad = copy.deepcopy(job)
        dst = bad
        for k in path[:-1]:
            dst = dst[k]
        dst[path[-1]] = value
        tag = ".".join(map(str, path))
        refusals.append(refuse(lambda: verify(req, bad), tag))
        refuse(lambda: consume(req, bad), tag)
    for i in (-1, 64, True, 0.0):
        refusals.append(refuse(lambda: request(i), f"order={i!r}"))
    refusals.append(
        refuse(lambda: layout(dict(req, units="physical")), "unrecognized units")
    )
    refusals.append(refuse(lambda: optimize(request(1), job["plan"]), "stale layout"))
    refusals.append(refuse(lambda: schedule(request(1), job["plan"]), "stale schedule"))
    late = copy.deepcopy(job)
    for op in late["operations"]:
        for j in (2, 3, 5, 6):
            op[j] += 100
    late["makespan"] += 100
    check(not verify(req, late)["on_time"], "deadline")
    refusals.append(refuse(lambda: consume(req, late), "late consumer"))
    return refusals


def trial(req, arm):
    start = time.perf_counter_ns()
    if arm == "strong":
        artifact = direct(req)
    else:
        candidate = layout(req)
        chosen = optimize(req, candidate) if arm == "enterprise" else candidate
        artifact = schedule(req, chosen)
    planned = time.perf_counter_ns()
    report = verify(req, artifact)
    finished = consume(req, artifact)
    end = time.perf_counter_ns()
    check(report["artifact_hash"] == finished["artifact_hash"], "consumer binding")
    check(report["waste"] == finished["waste"], "stock reconciliation")
    return (
        dict(
            artifact=artifact,
            quality=report,
            consumer=finished,
            modeled_milliunits=5000 * report["sheets"] + 10 * report["makespan"],
        ),
        [planned - start, end - planned],
    )


def study(i):
    req = request(i)
    variants = ["shelf", "strong", "enterprise"]
    rng = random.Random(8000 + i)
    outcomes, times = {}, dict((a, []) for a in variants)
    for _ in range(5):
        rng.shuffle(variants)
        for arm in variants:
            state, elapsed = trial(req, arm)
            check(state == outcomes.setdefault(arm, state), "repeat divergence")
            times[arm].append(elapsed)
    slicing = schedule(req, _slicing(req))
    sheets = verify(req, slicing)["sheets"]
    areas = sum(w * h for w, h in req["parts"])
    check(outcomes["strong"]["quality"]["sheets"] <= sheets, "weaker than slicing")
    return dict(
        request=req,
        baseline=layout(req),
        outcomes=outcomes,
        area_lower_bound=(areas + WIDTH * HEIGHT - 1) // (WIDTH * HEIGHT),
        slicing_optimum=sheets,
        ns=times,
    )


def metrics(rows, arm):
    outcomes = [row["outcomes"][arm] for row in rows]
    sheets = sum(y["quality"]["sheets"] for y in outcomes)
    waste = sum(y["consumer"]["waste"] for y in outcomes)
    times = [sum(sample) for row in rows for sample in row["ns"][arm]]
    return dict(
        sheets=sheets,
        waste_cells=waste,
        utilization_ppm=1_000_000 - (1_000_000 * waste) // (sheets * WIDTH * HEIGHT),
        on_time=sum(y["quality"]["on_time"] for y in outcomes),
        modeled_milliunits=sum(y["modeled_milliunits"] for y in outcomes),
        matched_area_bound=sum(
            y["quality"]["sheets"] == r["area_lower_bound"]
            for y, r in zip(outcomes, rows)
        ),
        median_ns=int(statistics.median(times)),
        p95_ns=sorted(times)[303],
        maximum_ns=max(times),
    )


def summary(rows, refusals):
    return dict(
        status="PASS",
        orders=len(rows),
        scope="Isolated algorithms and virtual consumption, before transport, signing and settlement",
        design="64 fixed synthetic orders. Five shuffled repetitions with perf_counter_ns. Timing pairs give planning and verify+consume. Nearest-rank p95 over 320 trials per arm.",
        model="5000 milliunits per sheet and 10 per schedule tick. No ledger transfers. Deadlines are simulated ticks.",
        controls={k: metrics(rows, k) for k in ("shelf", "strong", "enterprise")},
        malformed_rejected=refusals,
        artifacts={f"goods/{i:02}.json": digest(row) for i, row in enumerate(rows)},
    )


def run(root):
    path = root / "production-results.json"
    refusals = negatives()
    rows = []
    if path.exists():
        result = json.loads(path.read_text())
        for i in range(64):
            row = json.loads((root / f"goods/{i:02}.json").read_text())
            fresh = study(i)
            fresh["ns"] = row["ns"]
            check(digest(fresh) == digest(row), "artifact replay")
            rows.append(row)
        check(result == summary(rows, refusals), "stale summary")
    else:
        check(not (root / "checksums.sha256").exists(), "sealed run")
        (root / "goods").mkdir(parents=True, exist_ok=True)
        for i in range(64):
            row = study(i)
            file = root / f"goods/{i:02}.json"
            if file.exists():
                saved = json.loads(file.read_text())
                row["ns"] = saved["ns"]
                check(saved == row, "partial replay mismatch")
            else:
                file.write_text(json.dumps(row, sort_keys=True, indent=2) + "\n")
            rows.append(row)
        result = summary(rows, refusals)
        path.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    print("PASS", len(refusals), "negative cases", result["controls"])


if __name__ == "__main__":
    run(Path(os.environ["R"]))
