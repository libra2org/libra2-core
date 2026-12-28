"""Offline, self-contained views derived from verified private traces."""

import json, os
from pathlib import Path
from check import audit, load

R = Path(os.environ["R"])


def trace(label):
    d = R / load(R / ("native-" + label + ".json"))["folder"]
    audit(d)
    records = load(d / "proof.json")
    tx = records[0]["events"]
    log = load(d / "events.json")
    roles = {}
    seen = {}
    book = None
    frames = []
    for event in log:
        tag = event["event"]
        if tag == "audited":
            break
        if tag == "final":
            row = tx[event["revision"] - 1]
            book = row["book"]
            assert event["op"] == row["packet"][0][4]
        if tag in ("stopped", "started"):
            roles[event["process"]] = tag == "started"
        if (
            not book
            or tag in ("outbox", "active")
            or (tag == "stopped" and event["process"].startswith("v"))
        ):
            continue
        if tag == "queue":
            for n, phase in zip(event["orders"], event["phases"]):
                seen[str(n) + "/" + str(event["attempt"])] = phase
        frames.append(
            dict(event=event, rev=book["rev"], peers=roles.copy(), queue=seen.copy())
        )
        if tag == "final" and event["revision"] == len(tx):
            break
    return dict(
        frames=frames,
        transactions=tx,
        threshold=records[1]["threshold"],
        power=records[1]["power"],
        replicas=len(records) - 1,
    )


def optional(name):
    p = R / (name + ".json")
    return load(p) if p.exists() else None


def render():
    data = dict(
        traces={k: trace(k) for k in ["success", "uncertain", "exchange", "delayed"]},
        science=optional("comparison"),
        speed=optional("performance"),
        release=optional("publication"),
    )
    html = (
        Path(__file__)
        .with_name("view.html")
        .read_text()
        .replace(
            "/*DATA*/null",
            json.dumps(data, separators=(",", ":")).replace("<", r"\u003c"),
        )
    )
    (R / "observatory.html").write_text(html)
    print(R / "observatory.html")


if __name__ == "__main__":
    render()
