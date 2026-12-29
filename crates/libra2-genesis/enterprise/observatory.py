"""Produce a single offline HTML file from this study's authenticated histories.

The renderer copies public receipt data, never identity stores or raw transactions.
Economic simulation summaries are kept separate from finalized monetary records.
"""

import json
import os
from pathlib import Path

from account import ROLE, audit, initial, load, replay, verify

R = Path(os.environ["R"])
HERE = Path(__file__).resolve().parent
CASES = ("dissolve", "renew", "suspended", "residual", "adverse")
SEATS = {2: 2, 3: 10}


def optional(name):
    path = R / (name + ".json")
    return load(path) if path.is_file() else None


def advisory(event, last):
    """Check signed side-channel records separately from ledger intents."""
    tag = event["event"]
    public = last["keys"]
    net = last["deployment"]
    if tag == "discovery":
        ads = {}
        for role, (item, sig) in event["offers"].items():
            i = item["principal"]
            assert ROLE[i] == role
            verify(public[i], "ad", [net, item], sig)
            ads[role] = item
        event["offers"] = ads
    elif tag == "replacement discovered":
        ad = event["advertisement"]
        verify(public[ad["principal"]], "ad", [net, ad], event.pop("signature"))
    elif tag == "ballot":
        votes = []
        for vote, sig in event["votes"]:
            assert vote["net"] == net and vote["revision"] == last["rev"]
            i = next(k for k, v in ROLE.items() if v == vote["role"])
            verify(public[i], "vote", vote, sig)
            votes.append({k: v for k, v in vote.items() if k != "net"})
        event["votes"] = votes
    elif tag == "bid":
        terms = event["terms"]
        assert terms[:2] == [net, last["rev"]]
        verify(public[SEATS[terms[3]]], "bid", terms, event.pop("signature"))
        event["terms"] = terms[1:]


def trace(summary):
    folder = R / summary["folder"]
    assert folder.resolve().parent == R.resolve()
    final = audit(folder)
    assert summary["result"] == final
    proof = load(folder / "proof.json")
    raw = proof[0]["events"]
    native = summary["mechanism"] == "native"
    assert native == (len(proof) == 8)
    b = initial(load(folder / "deployment.json"))
    tx = []
    log = load(folder / "events.json")
    frames = []
    active = set()
    pending = None
    for e in log:
        tag = e["event"]
        if tag in {"started", "stopped"}:
            role = e["process"]
            if tag == "started":
                active.add(role)
            else:
                active.discard(role)
            if not tx or role.startswith("v") or len(tx) == len(raw):
                continue
        elif tag == "active":
            continue
        elif tag == "outbox":
            pending = e["hash"]
            if not tx:
                continue
        elif tag == "final" or (
            tag == "distribution recovered" and e["revision"] == len(tx) + 1
        ):
            row = raw[len(tx)]
            assert row["revision"] == e["revision"]
            op = row["packet"][0][4]
            assert op == ("close" if tag == "distribution recovered" else e["op"])
            if native:
                assert row["hash"] == pending
            needed = replay(
                b, row["packet"], row["time_us"], final["deployment"], preview=True
            )
            b = row["book"]
            if tag == "distribution recovered":
                assert b["distribution"] == e["distribution"]
            else:
                assert b["cash"] == e["cash"] and b["escrow"] == e["escrow"]
            tx.append(
                dict(
                    book={
                        k: b[k]
                        for k in (
                            "phase",
                            "cash",
                            "rev",
                            "escrow",
                            "paid",
                            "revenue",
                            "distribution",
                            "generation",
                            "expiry",
                            "spend",
                            "jobs",
                        )
                    },
                    op=op,
                    hash=row["hash"],
                    signers=[ROLE[k] for k in needed],
                    version=row["version"],
                    expires=row["packet"][0][1],
                    terms=row["packet"][0][5],
                    index=len(frames),
                )
            )
            pending = None
        elif tag == "audited":
            break
        else:
            advisory(e, b)
        if tx:
            frames.append(dict(event=e, rev=b["rev"], online=sorted(active)))
    assert tx and len(tx) == len(raw)
    artifacts = load(folder / "receipts.json")
    for bundle in artifacts.values():
        del bundle["signature"]
    return dict(
        frames=frames,
        transactions=tx,
        receipts=artifacts,
        charter=b["charter"],
        deployment=b["deployment"],
        mechanism=summary["mechanism"],
        databases=len(proof) - 1,
    )


def render():
    traces = {}
    for label in CASES:
        result = optional("native-" + label) or optional("direct-" + label)
        if result:
            traces[label] = trace(result)
    data = {
        k: optional(k)
        for k in (
            "economic-comparison",
            "learning-results",
            "production-results",
            "economic-reconciliation",
            "status",
            "publication",
            "performance",
            "formation-report",
            "invariant-results",
        )
    }
    qualification = optional("operator-qualification") or {}
    data["qualification"] = {
        k: qualification[k]
        for k in (
            "physical_multi_host",
            "independent_runtime_attestation",
            "independent_operators",
            "software_conformance",
            "hardware_custody",
            "negative_admissions",
        )
        if k in qualification
    }
    data["traces"] = traces
    data["charter"] = load(HERE.parents[1] / "genesis-v2/src/lab/enterprise.json")
    template = (HERE / "view.html").read_text()
    assert template.count("/*DATA*/ null") == 1
    content = json.dumps(data, separators=(",", ":"), allow_nan=False).replace(
        "<", r"\u003c"
    )
    (R / "observatory.html").write_text(template.replace("/*DATA*/ null", content))
    print(R / "observatory.html")


if __name__ == "__main__":
    render()
