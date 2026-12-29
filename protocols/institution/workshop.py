"""Bounded local production roles. A consumer installs each cut list atomically."""

import json, sys, secrets, sqlite3
from collections import Counter


def work(role, x):
    if role == "directory":
        return {"org": x["org"], "endpoint": "layout.v1", "generation": x["generation"]}
    if role == "market":
        return [
            {"supplier": k, "price": base + secrets.randbelow(3), "capacity": cap}
            for k, base, cap in [("mill", 8, 10), ("press", 9, 14)]
        ]
    if role == "intent":
        width = 30 + secrets.randbelow(60)
        small = width // 3 + secrets.randbelow(max(1, width // 8))
        return dict(
            width=width,
            pieces=[small, small, width - small, width - small],
            nonce=secrets.token_hex(16),
            avoided_cost=180 + secrets.randbelow(40),
            alternative=155 + secrets.randbelow(16),
        )
    if role == "planner":
        cost = x["cost"]
        price = cost + 70 + len(x["pieces"]) * 2
        return price if price <= x["avoided_cost"] and price < x["alternative"] else 0
    if role == "supplier":
        pieces = sorted(x["pieces"])
        return [[pieces.pop(), pieces.pop(0)] for _ in range(len(pieces) // 2)]
    if role == "production":
        if "input" in x:
            return [list(reversed(r)) for r in x["input"]]
        bins = []
        for p in sorted(x["pieces"], reverse=True):
            for b in bins:
                if sum(b) + p <= x["width"]:
                    b.append(p)
                    break
            else:
                bins.append([p])
        return bins
    if role == "check":
        bins = x["bins"]
        return (
            Counter(sum(bins, [])) == Counter(x["pieces"])
            and all(0 < sum(b) <= x["width"] for b in bins)
            and len(bins) == (sum(x["pieces"]) + x["width"] - 1) // x["width"]
        )
    if role == "consumer":
        db = sqlite3.connect("plant.sqlite")
        with db:
            db.execute(
                "create table if not exists cuts(id text primary key, artifact text, slots integer)"
            )
            artifact = json.dumps(x["bins"])
            changed = db.execute(
                "insert or ignore into cuts values(?,?,?)", (x["id"], artifact, len(x["bins"]))
            ).rowcount
            if (
                db.execute("select artifact from cuts where id=?", (x["id"],)).fetchone()[0]
                != artifact
            ):
                raise ValueError("conflicting installation")
        return [changed, db.execute("select sum(slots) from cuts").fetchone()[0]]
    raise ValueError("unrecognized workshop role")


if __name__ == "__main__":
    for line in sys.stdin:
        if len(line) > 8192:
            raise ValueError("limit")
        print(json.dumps(work(sys.argv[1], json.loads(line))), flush=True)
