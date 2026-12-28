"""Same workloads and same faults. Never pool simulator and ledger estimates."""

from runtime import R, V, inspect, load, put
from check import audit, verify
import json, sys, hashlib, statistics, random, math
from collections import defaultdict
from pathlib import Path


def save(path, obj):
    if path.exists():
        assert load(path) == obj, path
    else:
        put(path, obj)


def mean(v):
    return statistics.fmean(v)


def p95(v):
    return sorted(v)[math.ceil(0.95 * len(v)) - 1]


def dist(v):
    return dict(
        n=len(v), values=v, mean=mean(v), median=statistics.median(v), p95=p95(v)
    )


def performance():
    reg = load(R / "native-registry.json")
    rows = [load(R / ("trial-%02d.json" % i)) for i in range(len(reg["schedule"]))]
    errors = [load(p) for p in sorted(R.glob("interrupt-*.json"))]
    profile = defaultdict(lambda: defaultdict(list))
    for row in rows:
        path = R / row["folder"]
        assert audit(path)["cash"] == row["balances"]
        row["penalty"] = 0
        for e in errors:
            if e["task"] == [row[k] for k in ("section", "world", "kind", "arm")]:
                assert not e["timings"] and not (e["book"] or {}).get(
                    "rev", 0
                ), "audit partial on-chain work before scoring"
                row["penalty"] += e["seconds"]
        row["total_cost"] = row["cost"] + 0.025 * row["penalty"]
        row["all_seconds"] = row["seconds"] + row["penalty"]
        row["adjusted_net"] = row["net"] - 0.025 * row["penalty"] / 4
        if row["section"] == "speed":
            k = row["kind"] + "/" + row["arm"]
            per = defaultdict(float)
            for log in sorted((V / "private" / row["folder"]).glob("*/profile.jsonl")):
                for line in log.read_text().splitlines():
                    task, parse, process, commit, encode = json.loads(line)
                    per["serialization"] += (parse + encode) / 1e6
                    per["db_commit"] += commit / 1e6
                    per[task] += process / 1e6
            for name, v in per.items():
                profile[k][name].append(v)
    policies = {}
    for kind in ("direct", "replicated", "native"):
        for arm in "BCDE":
            rs = [
                r
                for r in rows
                if r["section"] == "policy" and r["kind"] == kind and r["arm"] == arm
            ]
            assert len(rs) == 3
            policies[kind + "/" + arm] = dict(
                orders=12,
                on=sum(r["on"] for r in rs),
                rescues=sum(r["rescued"] for r in rs),
                swaps=sum(r["swap"] for r in rs),
                net=mean([r["adjusted_net"] for r in rs]),
                cost=mean([r["total_cost"] for r in rs]),
                seconds=mean([r["all_seconds"] for r in rs]),
            )
    groups = {}
    for arm in ("serial", "parallel", "combined", "batch", "direct"):
        rs = sorted(
            [
                r
                for r in rows
                if r["section"] == "speed"
                and (
                    r["kind"] == "direct"
                    if arm == "direct"
                    else r["kind"] == "native" and r["arm"] == arm
                )
            ],
            key=lambda r: r["world"],
        )
        assert len(rs) == 3 and all(
            r["on"] == 4 and r["rescued"] == 1 and not r["unresolved"] for r in rs
        )
        groups[arm] = rs
    for block in zip(*groups.values()):
        assert all(
            r["assigned"] == block[0]["assigned"]
            and r["balances"] == block[0]["balances"]
            for r in block
        )
    for rs in groups.values():
        for i, r in enumerate(rs):
            r["incremental"] = r["total_cost"] - groups["direct"][i]["total_cost"]
    keys = "incremental total_cost full_seconds setup verification all_seconds dependencies gas signatures capital_per planning_ms approval submission finality load".split()
    results = {
        k: {field: dist([v[field] for v in rs]) for field in keys}
        for k, rs in groups.items()
    }
    rng = random.Random(70)
    deltas = {}
    for a, b in (
        ("serial", "parallel"),
        ("parallel", "combined"),
        ("combined", "batch"),
        ("serial", "batch"),
    ):
        effects = {}
        for key, func in [
            ("dependencies", mean),
            ("all_seconds", p95),
            ("incremental", mean),
            ("capital_per", mean),
        ]:

            def reduction(index):
                def value(group):
                    return func([groups[group][i][key] for i in index])

                return 1 - value(b) / value(a)

            draws = sorted(reduction(rng.choices(range(3), k=3)) for _ in range(4096))
            effects[key] = dict(
                reduction=reduction(range(3)), bootstrap95=[draws[102], draws[3993]]
            )
        deltas[a + "/" + b] = effects
    summary = dict(
        policy=policies,
        matched=results,
        effects=deltas,
        retries=[{k: e[k] for k in ("folder", "task", "seconds")} for e in errors],
        worker_ms={
            k: {name: mean(v) for name, v in d.items()} for k, d in profile.items()
        },
        boundary=reg["metrics"],
        intervals=reg["intervals"],
        note="Host contention, three blocks, exploratory. Worker sums overlap wall time. Full cost includes infrastructure retries. Quorum, polling and confirmation combined in finality. No isolated consensus-time inference.",
    )
    save(R / "performance.json", summary)
    print("Matched trials", len(rows), deltas["serial/batch"], policies)


def recovery():
    report = {}
    for label in ("success", "uncertain", "delayed", "exchange"):
        row = load(R / ("native-" + label + ".json"))
        path = R / row["folder"]
        terminal = audit(path)
        events = load(path / "events.json")
        decisions = []
        for e in events:
            if e["event"] == "offer":
                msg, sig = e["quote"]
                assert msg[0] == terminal["deployment"] and msg[2] in (3, 4)
                verify(
                    terminal["keys"][10 if msg[2] == 3 else 12], "capacity", msg, sig
                )
            if e["event"] == "decision":
                decisions.append(e["proposal"])
        if label in ("success", "uncertain"):
            for peer in ["owner1", "owner2", "planner"]:
                assert any(
                    e["event"] == "stopped" and e["process"] == peer and e["code"] == -9
                    for e in events
                )
            assert [d["selected"] for d in decisions] == [
                "hold",
                "rescue" if label == "success" else "hold",
            ]
            assert terminal["jobs"][0]["applied"] == (label == "success")
            assert (
                terminal["jobs"][1]["applied"]
                and terminal["jobs"][2]["phase"] == "unfinished"
            )
            assert terminal["escrow"] == (0 if label == "success" else 18)
            start = next(
                e["seconds"]
                for e in events
                if e["event"] == "stopped" and e["process"] == "planner"
            )
            row["reconstruct_s"] = (
                next(e["seconds"] for e in events if e["event"] == "reconstructed")
                - start
            )
            row["resolution_s"] = (
                max(e["seconds"] for e in events if e["event"] == "final") - start
            )
        assert sum(row["balances"]) + row["escrow"] == 300
        report[label] = dict(row, decisions=decisions, jobs=terminal["jobs"])
    save(R / "recovery-report.json", report)
    print(
        "Recovery", [(k, row["balances"], row["escrow"]) for k, row in report.items()]
    )


def deep():
    cases = sorted(p.parent for p in R.glob("x-*/proof.json"))
    pins = set()
    native = rev = 0
    for path in cases:
        b = inspect(path)
        assert b["deployment"] not in pins
        pins.add(b["deployment"])
        if load(path / "deployment.json")["anchor"]["chain"] == 4:
            native += 1
            rev += b["rev"]
        print(path.name, b["rev"], b["escrow"], flush=True)
    split = R / load(R / "partition.json")
    assert [
        e["revision"] for e in load(split / "events.json") if e["event"] == "partition"
    ] == [2, 2, 5]
    result = dict(
        deployments=len(cases),
        native=native,
        databases=native * 7,
        native_revisions=rev,
        deployments_sha256=hashlib.sha256(
            json.dumps(sorted(pins)).encode()
        ).hexdigest(),
    )
    save(R / "audit.json", result)
    print(result)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode in ("recovery", "audit"):
        recovery()
    if mode in ("performance", "audit"):
        performance()
    if mode == "audit":
        deep()
