"""Render a self-contained Genesis IX explorer from verified private evidence."""

import json
import os
from pathlib import Path

from account import audit, initial, replay, verify
from goods_projection import audit as project, load_args, load, eq, require

ROOT = Path(os.environ["R"])
HERE = Path(__file__).resolve().parent
CASES = ("continuity", "short", "reversal", "conformance", "partition", "smoke")
PUBLIC_FIELDS = {
    "decision": "proposal",
    "replacement": "state cheaper",
    "local": "row",
    "consumer restart": "demand",
    "applied": "demand use",
    "refusal": "test",
    "effect": "sheet rows quality artifact",
    "partition": "group revision",
    "recovered": "revision",
    "relay_error": "revision number",
    "rebroadcast": "revision number",
    "outbox": "revision hash",
    "audited": "revision",
}


def optional(name):
    source = ROOT / (name + ".json")
    return load(source) if source.is_file() else None


def trace(record):
    folder = ROOT / record["folder"]
    require(
        folder.resolve().parent == ROOT.resolve() and not folder.is_symlink(),
        "history path",
    )
    b = audit(folder)
    eq(b, record["result"], "recorded terminal")
    args = load_args(folder)
    cfg, proof, pin, receipts, local, events = args
    projection = project(*args)
    require(
        projection["mechanism"] == "native" and record["mechanism"] == "native",
        "native required",
    )
    previous = initial(cfg)
    ledger = []
    for entry in proof[0]["events"]:
        pkt = entry["packet"]
        v = entry["book"]
        approvals = replay(previous, pkt, entry["time_us"], pin, preview=True)
        ledger.append(
            dict(
                rev=v["rev"],
                cash=v["cash"],
                org=v["org"],
                closed=v["closed"],
                paused=v["paused"],
                earnings=v["earnings"],
                phase=v["phase"],
                escrow=v["escrow"],
                jobs=v["jobs"],
                dist=v["distributions"],
                generation=v["generation"],
                signers=approvals,
                op=pkt[0][4],
                rows=pkt[0][5],
                hash=entry["hash"],
                version=entry["version"],
                gas=entry["gas"],
            )
        )
        previous = v
    frames = []
    cursor = 0

    def final(rev, seconds=None):
        nonlocal cursor
        require(cursor <= rev <= len(ledger), "revision order")
        while cursor < rev:
            cursor += 1
            frames.append(
                dict(
                    rev=cursor,
                    tag="final",
                    seconds=seconds if cursor == rev else None,
                    op=ledger[cursor - 1]["op"],
                )
            )

    for event in events:
        tag = event["event"]
        if tag == "final":
            final(event["revision"], event["seconds"])
            tx = ledger[cursor - 1]
            eq(
                [event[k] for k in ["cash", "escrow", "op"]],
                [tx[k] for k in ["cash", "escrow", "op"]],
                "finality log",
            )
            continue
        if not cursor:
            continue
        frame = dict(rev=cursor, tag=tag, seconds=event["seconds"])
        if tag in ("started", "stopped"):
            if event["process"] not in ("planner", "replacement") or cursor == len(
                ledger
            ):
                continue
            frame["role"] = event["process"]
        elif tag == "vote":
            frame["votes"] = []
            for item, sig in event["votes"]:
                index = {"owner2": 2, "issuer": 7, "clock": 8}[item["role"]]
                verify(b["keys"][index], "ballot", [pin, item], sig)
                frame["votes"].append(item)
        elif tag == "quote":
            ans = event["answer"]
            require(ans[0] == pin, "quote binding")
            verify(b["keys"][{2: 2, 3: 10}[ans[2]]], "quote", ans, event["signature"])
            frame["quote"] = ans[1:]
        elif tag == "requirement":
            frame.update(owner=event["signer"], requirements=event["spec"][1:])
        elif tag in PUBLIC_FIELDS:
            frame.update(
                {k: event[k] for k in PUBLIC_FIELDS[tag].split() if k in event}
            )
            if tag == "audited":
                final(len(ledger))
        else:
            continue
        frame["rev"] = cursor
        frames.append(frame)
    final(len(ledger))
    return dict(
        folder=folder.name,
        pin=pin,
        ledger=ledger,
        frames=frames,
        keys=b["keys"],
        committee=b["committee"],
        receipts=receipts,
        local=local,
        projection=projection,
        validators=[
            dict(
                replica=x["replica"],
                power=x["power"],
                threshold=x["threshold"],
                verified=x["verified"],
                status=x["status"],
            )
            for x in proof[1:]
        ],
    )


def render():
    path = ROOT / "observatory.html"
    if (ROOT / "checksums.sha256").exists():
        require(path.is_file(), "no sealed report")
        return path
    traces = {}
    for case in CASES:
        record = optional("native-" + case)
        if record:
            traces[case] = trace(record)
    require(traces, "a finished native history is required")
    reports = {
        "pool": "pooled-production",
        "futures": "futures",
        "parent": "science-parent-futures",
        "intelligence": "intelligence-cost",
        "registry": "strategy-registry",
        "challenge": "strategy-evolution",
        "econ": "economic-comparison",
        "dividend": "cooperation-dividend",
        "license": "license-compliance",
        "status": "status",
        "operators": "operator-qualification",
        "pub": "publication",
        "gap": "centralized-gap-analysis",
        "speed": "performance",
    }
    data = {k: optional(n) for k, n in reports.items()}
    if data["license"]:
        data["license"] = {
            k: data["license"][k]
            for k in ["status", "findings", "rejected"]
            if k in data["license"] and type(data["license"][k]) in (str, int)
        }
    if data["operators"]:
        data["operators"] = {
            k: data["operators"][k]
            for k in [
                "physical_multi_host",
                "independent_runtime_attestation",
                "independent_operators",
                "software_conformance",
                "hardware_custody",
                "transport_probe",
                "partition_restarts",
                "negative_admissions",
            ]
        }
    if data["pub"]:
        data["pub"] = {
            k: data["pub"][k]
            for k in [
                "time",
                "merged_all",
                "inventory",
                "targets",
                "pull_requests",
                "scope",
                "open_changes",
            ]
            if k in data["pub"]
        }
    data["traces"] = traces
    data["evidence"] = [
        p
        for p in [x + ".json" for x in reports.values()]
        + [
            "goods-projection.json",
            "goods-cases.json",
            "material-conservation.json",
            "recovery-report.json",
            "continuous-accounting.json",
            "branch-ledger.json",
            "experiment-registry.json",
            "security-report.md",
            "reproduction-guide.md",
            "economic-routing.json",
            "enterprise-lifecycle.json",
        ]
        if (ROOT / p).is_file()
    ]
    payload = json.dumps(
        data, ensure_ascii=True, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    view = (HERE / "view.html").read_text()
    require(view.count("/*SNAPSHOT*/") == 1, "missing slot")
    tmp = path.with_suffix(".partial")
    tmp.write_text(view.replace("/*SNAPSHOT*/", payload))
    tmp.replace(path)
    return path


if __name__ == "__main__":
    print(render())
