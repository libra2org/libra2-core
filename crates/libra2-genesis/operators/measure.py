"""Independent aggregation. Group the nine repeats of a demand by world."""

import statistics, math, sys
from trial import *
from statistics import mean
from itertools import product
from check import mutations
from cohort import protocol

sys.path.insert(0, str(HERE.parent / "production"))
from report import critical, paired


def quantile(values, p):
    return (
        round(sorted(values)[max(0, math.ceil(len(values) * p) - 1)], 5)
        if values
        else None
    )


def simulate(case, world, arm):
    h = [0] * 4
    sold = [[0, 0], [0, 0]]
    total = done = coverage = unknown = 0
    for i in range(3):
        demand, costs, hazards = arrivals(case, world, i)
        bids = [
            quote(j + 1, demand, costs[j], arm == "learn", sold[j]) for j in range(2)
        ]
        if arm == "single":
            bids = [
                [[j[0], 2, j[4]] for j in demand],
                [[j[0], 1, j[4]] for j in demand],
            ]
        rows = plan(i * 5, demand, bids, h, "fixed" if arm == "single" else arm)[
            "terms"
        ]
        for j in range(2):
            sold[j][0] += len(bids[j])
            sold[j][1] += sum(1 for t in rows if j == 0 or t[9])
        finished = {}
        for t in rows:
            k = t[0]
            fail, corr, gap = hazards[k]
            coverage += bool(t[9])
            if gap:
                unknown += 1
                continue
            h[0] += 1
            h[1] += fail
            if fail and t[9]:
                h[2] += 1
                h[3] += int(not corr)
            if not fail or (t[9] and not corr):
                finished[k] = 0
        # No settlement time in this separate planning-only sensitivity analysis.
        total += score(demand, costs, rows, finished, [], 0, 0, 0, rows, 0)["value"]
        done += len(finished)
    return dict(orders=done, score=total / 30, options=coverage, unresolved=unknown)


def explore():
    d = {}
    for case in CASES:
        d[case] = {}
        for arm in ["single"] + ARMS:
            rows = [simulate(case, "shadow" + str(w), arm) for w in range(10)]
            d[case][arm] = dict(
                scores=rows,
                orders=sum(v["orders"] for v in rows),
                value=mean(v["score"] for v in rows),
                options=sum(v["options"] for v in rows),
                unknown=sum(v["unresolved"] for v in rows),
            )
    put(R / "exploration.json", d)
    put(
        R / "frontier.json",
        [
            dict(
                risk=p,
                common=c,
                loss=v,
                max_premium=max(0, p * (1 - c) * (v - 2) - 0.06 * 4 - 0.2),
            )
            for p, c, v in product([0.05, 0.2, 0.4, 0.7], [0.1, 0.5, 0.9], [14, 25, 36])
        ],
    )


def verify_world(folder, case, w, k, a):
    b = audit(folder)
    frames = load(folder / "windows.json")
    assert len(frames) == 3 and (
        not b["escrow"] or any(j["phase"].startswith("unknown") for j in b["jobs"])
    )
    cfg = load(folder / "deployment.json")
    charter = cfg["charter"]
    if k != "native":
        assert bytes(cfg["anchor"]["charter"]) == digest("charter", charter)
    events = load(folder / "proof.json")[0]["events"]
    for event in events:
        if k == "replicated":
            seen = set()
            for r, sig in event["replicas"].items():
                i = int(r[-1])
                assert 0 <= i < 3 and i not in seen
                seen.add(i)
                verify(
                    bytes(charter["replicas"][i]).hex(),
                    "replica",
                    [b["deployment"], event["revision"], event["packet"]],
                    sig,
                )
            assert len(seen) >= 2
    for j, f in enumerate(frames):
        jobs, cost, hazard = arrivals(case, w, j)
        assert (
            f["world"] == w
            and f["kind"] == k
            and f["policy"] == a
            and f["arrivals"] == jobs
        )
        assert f["realized"] == {str(i): v for i, v in hazard.items()}
        terms = f["proposal"]["terms"]
        assert terms == [
            item["terms"] for item in b["jobs"] if item["terms"][5] == 5 * j
        ]
        service = {
            x["terms"][0]: x
            for x in b["jobs"]
            if x["terms"][5] == 5 * j and x["applied"]
        }
        assert set(service) == {int(i) for i in f["completion"]}
        ids = {i for i in service if f["completion"][str(i)] <= 35}
        m = f["assessment"]
        assert len(ids) == m["on_time"] and len(terms) == m["sheets"]
        assert m["benefit"] == sum(v[1] for v in jobs if v[0] in ids)
        assert m["displacement"] == sum(cost[1][x[0] % 10] for x in terms if x[9])
        assert f["balances"][0] == (
            [240, 30, 30] if not j else frames[j - 1]["balances"][2]
        )
        assert f["balances"][2] == events[f["stages"][-1]["revision"] - 1]["cash"]
        assert all(
            e["op"] not in ["Shift", "reset"]
            for e in load(folder / "events.json")
            if e["event"] == "final"
        )
        assert math.isclose(sum(f["net"]), m["value"], abs_tol=1e-6)
    return frames, len(events), sum(e.get("gas", 0) for e in events)


def summarize():
    proto = protocol()
    summary = {}
    for case in proto["cases"]:
        allrows = {}
        scores = {}
        n = len(proto["worlds"])
        k = critical(n, 12 * len(proto["cases"]))
        for kind, arm in product(KINDS, ARMS):
            code = kind + "-" + arm
            scores[code] = []
            rows = []
            cal = []
            conditional = []
            regret = []
            revisions = gas = 0
            for w in proto["worlds"]:
                receipt = load(R / ("-".join([case, w, kind, arm]) + ".done"))
                block, nr, g = verify_world(R / receipt["name"], case, w, kind, arm)
                scores[code].append(sum(f["assessment"]["value"] for f in block) / 30)
                rows += block
                revisions += nr
                gas += g
                for f in block:
                    # Outcomes below are evaluator-only counterfactuals. No feedback to workers.
                    for i, p, q, _, _, buy, ask, _ in f["proposal"]["estimates"]:
                        failed, common, gap = f["realized"][str(i)]
                        if gap:
                            continue
                        cal.append((p - int(failed)) ** 2)
                        if failed:
                            conditional.append((q - int(not common)) ** 2)
                        if ask:
                            benefit = (f["arrivals"][i % 10][1] - 2) * int(
                                failed and not common
                            ) - ask
                            regret.append(max(0, benefit) - benefit * int(buy))
            values = [f["assessment"] for f in rows]
            recovery = [t for f in rows for t in f["recovery"]]
            delays = [v for x in values for v in x["latency"]]
            totals = {
                name: sum(v[name] for v in values)
                for name in (
                    "accepted",
                    "on_time",
                    "sheets",
                    "scrap",
                    "displacement",
                    "opportunity",
                    "overhead",
                    "option_count",
                    "unresolved",
                    "duration",
                    "late_cost",
                    "cpu",
                    "planning",
                )
            }
            totals.update(
                score=mean(scores[code]),
                worst=min(scores[code]),
                latency=[quantile(delays, p) for p in (0.5, 0.95)],
                recovery=[quantile(recovery, p) for p in (0.5, 0.95)],
                locked_peak=max(f["locked"] for f in rows),
                deposits=sum(f["deposit"] for f in rows),
                premium=sum(f["premium"] for f in rows),
                exposure=[
                    max(f["balances"][0][i] - f["balances"][1][i] for f in rows)
                    for i in range(3)
                ],
                benefit=[sum(f["net"][i] for f in rows) for i in range(3)],
                ending_cash=[
                    mean(f["balances"][2][i] for f in rows if f["window"] == 2)
                    for i in range(3)
                ],
                refusals=sum(10 - len(f["offers"][1]) for f in rows),
                issued_options=[
                    sum(
                        f["assessment"]["option_count"]
                        for f in rows
                        if f["window"] == i
                    )
                    for i in range(3)
                ],
                planner_bytes=sum(f["known_bytes"] for f in rows),
                transactions=revisions,
                gas=gas,
                primary_brier=mean(cal),
                conditional_brier=mean(conditional),
                option_regret=mean(regret),
            )
            allrows[code] = totals
        contrasts = {}

        def compare(left, right):
            contrasts[left + " minus " + right] = paired(
                [x - y for x, y in zip(scores[left], scores[right])], k
            )

        for kind in KINDS:
            compare(kind + "-fixed", kind + "-off")
            compare(kind + "-learn", kind + "-fixed")
        for arm in ARMS:
            for ref in KINDS[:2]:
                compare("native-" + arm, ref + "-" + arm)
        summary[case] = dict(
            metrics=allrows, scores=scores, intervals=contrasts, critical=k
        )
    put(R / "economy.json", summary)
    print("paired worlds", n, "deployments", len(scores) * n, flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "explore":
        explore()
    else:
        summarize()
