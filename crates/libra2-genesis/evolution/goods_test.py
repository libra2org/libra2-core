"""Matched material alternatives and controlled stock interruption tests."""

import copy
import json
import os
import random
import tempfile
from pathlib import Path

from goods import W, H, plan, verify, consume, digest, orientations, leftover, require
from goods_stock import Inventory, state


def refuse(fn):
    try:
        fn()
    except ValueError as exc:
        return str(exc)
    raise AssertionError("missing refusal")


def reuse(rows):
    """First customer optimizes alone. The stock merchant then tries the next
    part in either orientation on the same sheet, retaining the setup if possible.
    The first customer has no knowledge of the second demand.
    """
    first, second = rows
    base = plan([first])
    _, _, _, _, _, w, h = base["placements"][0]
    i, c = second[:2]
    base["requirements"] = digest(rows)
    if first[4] == second[4]:
        for a, b in orientations(second):
            if w + a <= W or h + b <= H:
                x, y = (w, 0) if w + a <= W else (0, h)
                base["placements"].append([i, c, 0, x, y, a, b])
                base["operations"].append([i, 2, 3])
                base["remnants"] = leftover(base["placements"], 1)
                verify(rows, base)
                return base
    next_plan = plan([second])
    base["sheets"] = 2
    base["materials"].append(second[4])
    item = next_plan["placements"][0]
    item[2] = 1
    base["placements"].append(item)
    base["operations"].append([i, 3, 4])
    base["remnants"] = leftover(base["placements"], 2)
    verify(rows, base)
    return base


def demand(case):
    rng = random.Random(90000 + case)
    x = rng.randint(2, 11)
    kinds = [
        [(7, 10, 0, 6, 0), (5, 10, 0, 6, 0)],
        [(7, 10, 0, 6, 0), (5, 10, 1, 6, 0)],
        [(x, 10, 1, 6, 0), (W - x, 10, 1, 6, 0)],
        [(7, 10, 0, 5, 0), (10, 5, 0, 6, 1)],
        [(7, 10, 0, 5, 0), (10, 5, 0, 6, 0)],
        [(x, 9, 2, 4, 1), (6, 9, 2, 2, 1)],
        [(x, 9, 1, 2, 1), (8, 9, 1, 2, 1)],
        [(5, 10, 2, 6, 1), (7, 10, 2, 6, 1)],
        [(8, 5, 1, 4, 1), (8, 5, 1, 4, 1)],
        [(9, 10, 2, 7, 1), (10, 10, 2, 7, 0)],
    ]
    if case % 16 < len(kinds):
        parts = kinds[case % 16]
    else:
        parts = [
            (
                rng.randint(1, W),
                rng.randint(1, H),
                rng.randint(0, 1),
                rng.randint(2, 7),
                rng.randint(0, 1),
            )
            for _ in range(2)
        ]
    return [[case * 2 + i, i, *part] for i, part in enumerate(parts)]


def option(rows, artifact):
    checks = verify(rows, artifact)
    uses = [consume(rows, artifact, row[1]) for row in rows]
    require(sum(v["area"] for v in uses) == checks["used"], "material totals")
    return dict(rows=rows, artifact=artifact, checks=checks, receipts=uses)


def comparison(case):
    rows = demand(case)
    independent = [option([r], plan([r])) for r in rows]
    options = {}
    for k, solver in [("merchant", reuse), ("joint", plan)]:
        try:
            candidate = solver(rows)
        except ValueError:
            # No machine-feasible pair. Keep the first order in release order.
            options[k] = independent[0]
        else:
            options[k] = option(rows, candidate)
    direct, joint = options["merchant"], options["joint"]

    # Hundredths of a synthetic unit. These are setup and material costs only.
    # Internal price splits never enter total surplus.
    def value(candidate):
        report = candidate["checks"]
        return (
            1200 * len(candidate["rows"])
            - 500 * report["sheets"]
            - 10 * report["finish"]
        )

    permission = [case % 13 != 12, case % 17 != 16]
    minimum = [0, 300 if case % 19 == 18 else 0]
    gross = value(joint) - value(direct)
    selections = {}
    for route, coordination in (
        ("remnants", 0),
        ("central", 0),
        ("spot", 40),
        ("standing", 15),
        ("selective", 40),
    ):
        gain = gross - coordination
        shares = [gain // 2, gain - gain // 2]
        allowed = all(permission) and all(s >= minimum[i] for i, s in enumerate(shares))
        # Spot and standing compare unconditional participation on consented
        # terms. Adaptive and central controls prefer a direct tie.
        choose = (
            route != "remnants"
            and len(joint["rows"]) == 2
            and joint["checks"]["sheets"] == 1
            and allowed
            and (gain > 0 or route in ("spot", "standing"))
        )
        selected = joint if choose else direct
        selections[route] = dict(
            selected="joint" if choose else "merchant",
            sheets=selected["checks"]["sheets"],
            deliveries=len(selected["rows"]),
            net=value(selected) - (coordination if choose else 0),
            proposal=shares,
            accepted=shares if choose else [0, 0],
        )
    return dict(
        rows=rows,
        independent=independent,
        **options,
        permission=permission,
        minimum=minimum,
        gross=gross,
        routes=selections
    )


def benchmark(root):
    cases = [comparison(i) for i in range(256)]
    controls = {}
    for route in cases[0]["routes"]:
        outcomes = [c["routes"][route] for c in cases]
        controls[route] = dict(
            joint=sum(r["selected"] == "joint" for r in outcomes),
            sheets=sum(r["sheets"] for r in outcomes),
            delivered=sum(r["deliveries"] for r in outcomes),
            net_hundredths=sum(r["net"] for r in outcomes),
        )
    require(
        all(
            c["routes"]["selective"]["selected"] == "merchant"
            for c in cases
            if c["gross"] <= 0
        ),
        "no-benefit pooling",
    )
    require(
        any(c["routes"]["selective"]["selected"] == "joint" for c in cases),
        "no positive controls",
    )
    require(
        controls["central"]["net_hundredths"]
        >= controls["selective"]["net_hundredths"],
        "strong control",
    )
    fixture = cases[0]
    require(
        [x["checks"]["sheets"] for x in fixture["independent"]] == [1, 1]
        and all(fixture[k]["checks"]["sheets"] == 1 for k in ["joint", "merchant"]),
        "exact fit",
    )
    emit(root, "goods-cases.json", cases)
    return dict(
        status="PASS",
        cases=len(cases),
        fixture=fixture,
        comparisons=controls,
        dataset_digest=digest(cases),
        positive=sum(c["gross"] > 0 for c in cases),
        ties=sum(c["gross"] == 0 for c in cases),
        scope="Pair-level materials microbenchmark. Merchant reuses stock and setup on the same cutter. Joint controls may rotate or reorder both outputs. Consent and benefit checks here are modeled. Signature and account checks require the ledger projection.",
        model="Hundredths, 1200 per delivered output, 500 per sheet, 10 per cutter tick. Route charges central 0, spot 40, standing 15 and selective 40 on joint work. Excludes formation, consensus and planning. No monetary posting.",
    )


def negatives():
    failures = {}
    rows = demand(0)
    job = plan(rows)
    for name, path, bad in [
        ("foreign owner", ["placements", 1, 1], 0),
        ("double claim", ["placements", 1, 0], 0),
        ("bad second part", ["placements", 1, 5], 4),
        ("overlap", ["placements", 1, 3], 6),
        ("forbidden rotation", ["placements", 1], [1, 1, 0, 7, 0, 10, 5]),
        ("wrong material", ["materials", 0], 3),
        ("free setup", ["operations", 0], [0, 0, 1]),
        ("equipment collision", ["operations", 1], [1, 1, 2]),
        ("late", ["operations", 1], [1, 6, 7]),
        ("deadline revision", ["requirements"], "invalid"),
        ("improper type", ["sheets"], True),
        ("false free area", ["remnants"], [[0, 0, 0, 1, 1]]),
    ]:
        altered = copy.deepcopy(job)
        dest = altered
        for k in path[:-1]:
            dest = dest[k]
        dest[path[-1]] = bad
        failures[name] = refuse(lambda: verify(rows, altered))
    failures["unaccounted remnant"] = refuse(
        lambda: verify(rows[:1], dict(plan(rows[:1]), remnants=[]))
    )
    failures["foreign consumer"] = refuse(lambda: consume(rows[:1], plan(rows[:1]), 1))
    failures["no shared timing"] = refuse(lambda: plan(demand(6)))
    failures["reused demand"] = refuse(lambda: plan([rows[0], rows[0]]))
    return failures


def inventory(path):
    db = Inventory(path)
    x, y = demand(0)
    failures = {}
    db.append("stock", "raw", 0)
    db.append("reserve", "x", "raw", [x], plan([x]), [0])
    failures["double reservation"] = refuse(
        lambda: db.append("reserve", "y", "raw", [y], plan([y]), [1])
    )
    db.append("start", "x")
    db.close()
    db = Inventory(path)
    failures["unconfirmed start cancellation"] = refuse(
        lambda: db.append("cancel", "x")
    )
    token = next(iter(db.append("cut", "x")["free"]))
    failures["recut"] = refuse(lambda: db.append("cut", "x"))
    db.append("reserve", "y", token, [y], plan([y]), [1])
    db.append("start", "y")
    db.append("cut", "y")
    z = [2, 0, 1, 1, 0, 8, 0]
    failures["spent remnant"] = refuse(
        lambda: db.append("reserve", "z", token, [z], plan([z]), [0])
    )
    for row in (x, y):
        i, c = row[:2]
        receipt = consume([row], plan([row]), c)
        db.append("accept", i, c, receipt)
        db.append("settle", i, c, receipt)
    db.append("stock", "pool", 0)
    failures["duplicate sheet"] = refuse(lambda: db.append("stock", "pool", 0))
    rows = [[2, 0, 7, 10, 0, 8, 0], [3, 1, 4, 10, 0, 8, 0]]
    pair = plan(rows)
    failures["absent consent"] = refuse(
        lambda: db.append("reserve", "xy", "pool", rows, pair, [0])
    )
    db.append("reserve", "xy", "pool", rows, pair, [0, 1])
    db.append("start", "xy")
    stock = db.append("cut", "xy")
    remnant = next(iter(stock["free"]))
    db.close()
    db = Inventory(path)
    a, b = [consume(rows, pair, i) for i in (0, 1)]
    db.append("accept", 2, 0, a)
    partial = db.append("settle", 2, 0, a)
    require(partial["parts"]["3"]["phase"] == "finished", "independent acceptance")
    failures["early pay"] = refuse(lambda: db.append("settle", 3, 1, b))
    failures["foreign acceptance"] = refuse(lambda: db.append("accept", 3, 0, a))
    failures["replayed acceptance"] = refuse(lambda: db.append("accept", 3, 1, a))
    failures["damaged second piece"] = refuse(
        lambda: db.append("accept", 3, 1, dict(b, area=1))
    )
    db.append("dispute", 3, 1, None)
    failures["disputed reissue"] = refuse(
        lambda: db.append("reserve", "again", remnant, [rows[1]], plan([rows[1]]), [1])
    )
    # A fully disjoint remnant remains usable even while another owner disputes.
    other = [4, 0, 1, 10, 0, 6, 0]
    db.append("reserve", "valid", remnant, [other], plan([other]), [0])
    db.append("start", "valid")
    quarantined = db.append("cut", "valid")
    require(quarantined["parts"]["3"]["phase"] == "disputed", "missing dispute")
    receipt = consume([other], plan([other]), 0)
    db.append("accept", 4, 0, receipt)
    db.append("settle", 4, 0, receipt)
    db.append("accept", 3, 1, b)
    final = db.append("settle", 3, 1, b)
    failures["repeat payment"] = refuse(lambda: db.append("settle", 3, 1, b))
    require(
        not final["held"]
        and not final["free"]
        and all(p["phase"] == "settled" for p in final["parts"].values()),
        "unresolved material",
    )
    events, head = db.events()
    db.close()
    require(state(events) == final, "restart")
    return dict(
        status="PASS",
        head=head,
        events=events,
        partial=partial,
        dispute=quarantined,
        final=final,
        physical_cells=final["sheets"] * W * H,
        refusals=failures,
        scope="Durable synthetic stock control. Settlement records eligibility transitions. No money is posted by this journal.",
    )


def emit(root, name, obj):
    dest = root / name
    if dest.exists():
        require(json.loads(dest.read_bytes()) == obj, "evidence drift " + name)
    else:
        require(not (root / "checksums.sha256").exists(), "sealed")
        with dest.open("x") as f:
            json.dump(obj, f, sort_keys=True, separators=(",", ":"))
            f.write("\n")


def run(root):
    if not (root / "checksums.sha256").exists():
        root.mkdir(parents=True, exist_ok=True)
    report = benchmark(root)
    report["negative_cases"] = negatives()
    with tempfile.TemporaryDirectory() as directory:
        material = inventory(Path(directory) / "material.sqlite")
    emit(root, "pooled-production.json", report)
    emit(root, "material-conservation.json", material)
    print(
        "PASS",
        report["comparisons"],
        len(report["negative_cases"]) + len(material["refusals"]),
        "refusals",
    )


if __name__ == "__main__":
    run(Path(os.environ["R"]))
