"""Read-only linkage of a single interrupted product to later customer decisions."""

import json
import sys

from study import R, V, get, digest
from audit21 import replay, runpath, by
from policy import CLIENTS, LIMIT, check, shortlist
from turnover import SCENARIOS, NOMINEES
from economics21 import evaluate
from comparison21 import fixed
from reports import verify_products
from inspection21 import unavailable
from timing21 import measure
from continuity import sources


def journal(root, name):
    return [
        json.loads(line)
        for line in (root / (name + "-business.ndjson")).read_text().splitlines()
    ]


def history(kind):
    check(kind in SCENARIOS)
    d = R / kind
    frozen = get(R / "freeze.json")
    expected = sources()
    # Six completed trials preceded the correction to west's SDK placement.
    # Only read those exact non-crash source manifests. Never rerun them.
    if (
        kind != "crash"
        and frozen["revision"] == "50faaabdbef5c588c2310d0755f89fab6ef3cc90"
        and expected["continuity.py"]
        == "a88b4c87420a621372e4502ab8e3cf9c0f4fbdd2392e546f332acefa1ee2603d"
    ):
        expected["continuity.py"] = (
            "da1b6cd1c7c946a4c0e92ab0012b575aab3a02ff55ec567e229d922cfd635059"
        )
    check(frozen["sources"] == expected)
    check(
        digest(d / "input")
        == frozen["seeds"][kind]
        == (d / "started").read_text().strip()
    )
    root = runpath(d)
    anchor = get(root / "anchor.json")
    check(anchor["kind"] == kind and anchor["revision"] == frozen["revision"])
    check(anchor["source"] == frozen["sources"]["workshop/sources/industry.move"])
    a = anchor["addresses"]
    who = {addr: n for n, addr in a.items()}
    states = {}
    versions = {}
    holds = []
    turns = []
    consumers = {}
    receipts = {}

    def observe(tx, prior, m):
        op = tx["function"]
        version = tx["version"]
        states[version] = m
        receipts[version] = tx
        if op in ("order", "consume", "deliver", "refund", "resolve", "hold"):
            key = tx["args"][1][2:]
            check((op, key) not in versions)
            versions[op, key] = version
            j = by(m["jobs"], "id", key)
            if op == "consume":
                consumers[key] = tx["tx_hash"][2:]
            if op == "refund":
                check(tx["payer"] == a["keeper"])
            if op == "order" and j["stage"] == 2:
                p = by(prior["people"], "id", j["root"])
                worker = who[p["controller"]] + "-" + who[j["supplier"]]
                check(a[worker] == tx["payer"])
                check(p["credit"] >= j["price"])
                check(versions["consume", j["parent"]] < version)
            for h in prior["jobs"]:
                if h["state"] == 3 and h["owner"] != j["owner"] and op == "consume":
                    holds.append([h["id"], key, version])
        if op == "rotate":
            key = tx["args"][1][2:]
            p = by(prior["people"], "id", key)
            if p["confirmed"]:
                turns.append([version, who[tx["payer"]], who[key]])

    result = replay(root, V / "blst.dylib", observe=observe)
    data = {j["id"]: j for j in result["jobs"]}
    shifts = []
    last = 0
    for i in range(6):
        m = get(root / f"shift-{i}.json")
        # A quiet shift can share its exact closing state with an earlier shift.
        closing = min(v for v, s in states.items() if v >= last and s == m)
        last = closing
        check(
            m["escrow"] == 0
            and not any(j["state"] < 4 or j["lot"] > i for j in m["jobs"])
        )
        shifts.append(
            dict(
                version=closing,
                remaining={
                    who[p["id"]]: LIMIT - p["gross"]
                    for p in m["people"]
                    if p["role"] != 3
                },
                sponsor=3000000 - sum(p["gross"] for p in m["people"]),
            )
        )
    check(last == max(states))
    seen = set()
    for row in result["choices"]:
        buyer = row["customer"]
        lot = row["need"]["lot"]
        check((buyer, lot) not in seen and 0 <= lot < 6)
        seen.add((buyer, lot))
        p = by(states[shifts[lot]["version"]]["people"], "id", a[buyer])
        past = [j for j in data.values() if j["root"] == a[buyer] and j["lot"] < lot]
        penalty = {}
        for j in past:
            penalty.setdefault(j["supplier"], [0, 0])[j["state"] - 4] += 1
        budget = LIMIT - sum(j["price"] for j in past)
        ceiling = min(row["need"]["value"], row["need"]["local"]) - 20000
        prices = {
            s["id"]: s["ask"] + s["assembly"]
            for s in states[shifts[lot]["version"]]["people"]
            if s["role"] == 2
        }
        check(
            p["role"] == 1
            and row["quotes"] == prices
            and row["limit"] == budget
            and row["ceiling"] == ceiling
        )
        check(row["choice"] == shortlist(prices, ceiling, budget, penalty))
        check(
            [
                j["supplier"]
                for j in data.values()
                if j["stage"] == 1 and j["lot"] == lot and j["root"] == a[buyer]
            ]
            == ([row["choice"]] if row["choice"] else [])
        )
    check(seen == {(n, i) for n in CLIENTS for i in range(6)})
    losses = get(root / "loss.json") if (root / "loss.json").exists() else []
    events = get(root / "events.json")
    removed = [
        v["actor"] for v in events if v["event"] == "removed" and v["code"] == -9
    ]
    check(removed == [n for e in losses for n in e["actors"]])
    recovered = []
    if kind == "crash":
        check(anchor["languages"]["west"] == "python")
        for row in journal(root, "west"):
            if row["event"] == "reconciled":
                t = receipts[row["version"]]
                check(
                    t["payer"] == a["west"]
                    and t["tx_hash"] == "0x" + row["hash"]
                    and t["success"]
                )
                check(
                    t["function"] == ("join" if row["phase"] == "signed" else "grant")
                )
                recovered.append([row["phase"], row["version"]])
        check(
            [p for p, v in recovered] == ["signed", "submitted", "final"]
            and [v for p, v in recovered] == sorted(set(v for p, v in recovered))
        )
    histories = []
    closures = []
    check(len(losses) <= (2 if kind == "exhausted" else 1))
    check(kind not in ("control", "dispute", "crash") or not losses)
    check(not turns or losses)
    check(len(turns) in (0, 2))

    for e in losses:
        lost = data[e["job"]]
        check(lost["stage"] == 2 and lost["lot"] == 0)
        cut = data[lost["parent"]]
        prime = who[lost["root"]]
        owner = who[cut["owner"]]
        check(
            e["actors"]
            == (
                [prime, owner]
                if kind == "absent"
                else ([prime] if lost["generation"] == 1 else [])
                + [who[lost["supplier"]]]
            )
        )
        if kind == "absent":
            key = lost["id"]
            op = "resolve" if lost["review"] else "refund"
            t = receipts[versions[op, key]]
            check(t["payer"] == a["keeper"] and t["version"] <= shifts[0]["version"])
            check(
                not any(
                    row["payer"] in (a[owner], a[prime])
                    for v, row in receipts.items()
                    if versions["order", key] < v <= shifts[0]["version"]
                )
            )
            closures.append(
                dict(
                    method=op,
                    version=t["version"],
                    job=key,
                    state=lost["state"],
                    gas=t["gas"],
                )
            )
            continue
        check(lost["state"] == 5 and not lost["review"])
        refund = versions["refund", lost["id"]]
        if lost["generation"] != 1:
            continue
        nominee = NOMINEES[prime]
        check([r[1:] for r in turns] == [[nominee, prime], ["steward", prime]])
        check(refund < turns[0][0] < turns[1][0])
        for n in (nominee, "steward"):
            proof = by(
                [r for r in journal(root, n) if r["event"] == "timeout-proof"],
                "job",
                lost["id"],
            )
            check(
                proof["version"] == refund
                and receipts[refund]["tx_hash"] == "0x" + proof["hash"]
            )
        for product in result["products"]:
            final = data[product["product"]]
            alt = data[final["parent"]]
            if alt["parent"] != cut["id"]:
                continue
            check(alt["generation"] == 2 and alt["supplier"] != lost["supplier"])
            ordered = versions["order", alt["id"]]
            check(
                turns[-1][0]
                < ordered
                < versions["consume", alt["id"]]
                < versions["consume", final["id"]]
            )
            sale = by(
                [r for r in journal(root, nominee) if r["event"] == "verified-sale"],
                "job",
                cut["id"],
            )
            check(sale["hash"] == consumers[cut["id"]] and sale["version"] < ordered)
            later = [
                p["product"]
                for p in result["products"]
                if p["owner"] == final["owner"]
                and p["lot"] > final["lot"]
                and data[p["product"]]["supplier"] == final["supplier"]
            ]
            histories.append(
                dict(
                    customer=owner,
                    prime=prime,
                    nominee=nominee,
                    cut=cut["id"],
                    cutPrice=cut["price"],
                    net=cut["price"] - 40000,
                    failed=who[lost["supplier"]],
                    refunded=lost["price"],
                    substitute=who[alt["supplier"]],
                    inputPrice=alt["price"],
                    assembly=final["price"],
                    product=product,
                    returns=later,
                    versions=[
                        versions["consume", cut["id"]],
                        versions["order", lost["id"]],
                        refund,
                        *[v for v, n, k in turns],
                        ordered,
                        versions["consume", alt["id"]],
                        versions["consume", final["id"]],
                    ],
                )
            )
    availability = [
        unavailable(root, anchor, p, consumers[p["product"]], V / "blst.dylib")
        for p in result["products"]
    ]
    result.update(
        closures=closures,
        inspection=availability,
        economy=evaluate(d, result),
        latency=measure(root, a, receipts, result["products"], versions, turns),
        matched=fixed(result, a, states, versions),
        consumer=verify_products([result]),
        scenario=kind,
        revision=anchor["revision"],
        losses=losses,
        rotations=turns,
        runway=shifts,
        histories=histories,
        crashes=recovered,
        duringDispute=holds,
        versions=len(states),
    )
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("expected one scenario")
    print(json.dumps(history(sys.argv[1]), indent=2, sort_keys=True))
