"""Require actual signed orders, delivery, use and payment in every SDK direction."""

from itertools import product
import json

from channel import load, require


def check_coverage(root, report):
    implementations = {}
    used = {}
    for path in root.glob("*-record.ndjson"):
        for event in map(json.loads, path.read_bytes().splitlines()):
            if event["event"] == "member":
                implementations[event["address"]] = event["runtime"]
            if event["event"] == "used":
                used[event["job"]] = event["receipt"]
    require(len(implementations) == 6)
    native = {}
    for row in load(root / "verified-users.json"):
        op = row["function"]
        if op in ("order", "deliver", "consume"):
            require(row["success"])
            job = row["args"][1][2:]
            native.setdefault(job, []).append(row)
    require(len(native) == report["paid"] == len(used) == 9 and report["escrow"] == 0)
    matrix = {}
    for job, rows in native.items():
        claim = report["claims"][job]
        a, b = claim["payer"], claim["seller"]
        require([r["sender"] for r in rows] == [a, b, a])
        require([r["function"] for r in rows] == ["order", "deliver", "consume"])
        require(
            used[job] == [job, claim["terms"], claim["code"]] and claim["state"] == 3
        )
        key = implementations[a] + "/" + implementations[b]
        require(key not in matrix)
        matrix[key] = dict(
            job=job,
            versions=[r["version"] for r in rows],
            hashes=[r["hash"] for r in rows],
            net=claim["price"] - 10000,
        )
    languages = ("python", "rust", "typescript")
    require(set(matrix) == {x + "/" + y for x, y in product(languages, repeat=2)})
    return dict(scope="Technical coverage only. Shared orchestration.", pairs=matrix)
