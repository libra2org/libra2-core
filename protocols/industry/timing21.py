"""Descriptive wall-clock timings, separate from native proof verdicts."""

import json
import math

from policy import check


def distribution(samples):
    data = sorted(samples)

    def q(p):
        return data[math.ceil(len(data) * p) - 1] if data else None

    return dict(n=len(data), p50=q(0.5), p95=q(0.95), maximum=q(1))


def measure(root, addresses, receipts, products, versions, turns):
    # A killed process can leave no local timing for a certified transaction.
    clocks = {}
    latencies = []
    for p in sorted(root.glob("*-record.ndjson")):
        actor = p.name.removesuffix("-record.ndjson")
        for line in p.read_text().splitlines():
            row = json.loads(line)
            if row["event"] != "receipt":
                continue
            version = row["version"]
            tx = receipts.get(version)
            if not tx:
                continue
            check(row["hash"] == tx["tx_hash"][2:] and tx["payer"] == addresses[actor])
            check(row["op"] == tx["function"] and row["gas"] == tx["gas"])
            check(type(row["elapsed"]) is int and row["elapsed"] >= 0)
            clocks[version] = row["ms"]
            latencies.append(row["elapsed"])

    def delta(lo, hi):
        if lo in clocks and hi in clocks and clocks[hi] >= clocks[lo]:
            return [clocks[hi] - clocks[lo]]
        return []

    delivery = []
    for p in products:
        who = next(n for n, a in addresses.items() if a == p["owner"])
        rows = [
            json.loads(s)
            for s in (root / (who + "-business.ndjson")).read_text().splitlines()
        ]
        (choice,) = [
            r for r in rows if r["event"] == "choice" and r["need"]["lot"] == p["lot"]
        ]
        (used,) = [
            r for r in rows if r["event"] == "used" and r["product"] == p["product"]
        ]
        if used["ms"] >= choice["ms"]:
            delivery.append(used["ms"] - choice["ms"])
    refunds = [v for (op, _), v in versions.items() if op == "refund"]
    return dict(
        units="host milliseconds",
        walletSubmitThroughProof=distribution(latencies),
        missingWalletReceipts=len(set(receipts) - set(clocks)),
        choiceToUse=distribution(delivery),
        refundToRatification=distribution(
            delta(min(refunds), turns[-1][0]) if turns and refunds else []
        ),
        limits="Descriptive local clocks. Missing receipts are censored. Discovery and finality alone were not timed independently.",
    )
