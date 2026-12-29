"""Offline Genesis X acceptance. Use only locally trusted pins and verifier.
A captured ALink response or the planner's application log cannot establish payment.
"""

from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
import argparse
import json
import os
import sqlite3
import tempfile
import subprocess
import sys

from services import demand, digest, consume

ROOT = Path(os.environ["R"]).resolve()
STATE = Path(os.environ["V"]).resolve()
BIN = Path(os.environ["BIN"]).resolve() / "agent-wallet"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "alink"))
from alink.codec import canonical


def read(p):
    return json.loads(p.read_bytes())


def attest(operation, root, pin, waypoint, *args):
    command = [
        "/usr/bin/sandbox-exec",
        "-f",
        str(Path(os.environ["L"]) / "offline.sb"),
        BIN,
        operation,
        root,
        pin,
        waypoint,
        *args,
    ]
    result = subprocess.run(command, check=True, timeout=180, stdout=subprocess.PIPE)
    return json.loads(result.stdout.splitlines()[-1])


def verify_rows(history, receipts, summary):
    assert len(history["events"]) == 7 and history["unique_ids"] == 6
    assert not summary["pending"] and summary["reserved"] == 0
    assert sum(history["gas"]) == summary["gas"]
    assert (
        sum(history["balances"]) + sum(history["gas"]) + history["vault"]
        == 300000000002
    )
    assert history["vault"] == summary["balance"] == 10**10 - summary["spent"]
    byhash = {r["tx_hash"]: r for r in history["events"]}
    assert (
        len(byhash) == 7
        and len(receipts) == 6
        and len({r["id"] for r in receipts}) == 6
    )
    assert sum(r["status"] == "EXPIRED" for r in receipts) == 1
    assert summary["spent"] == sum(r["principal"] for r in receipts)
    for r in receipts:
        row = byhash.pop(r["tx_hash"])
        assert all(
            row[k] == r[k]
            for k in ("id", "gas", "version", "principal", "sequence", "balance")
        )
    failure = next(iter(byhash.values()))
    assert "MoveAbort" in failure["status"] and failure["principal"] is None


def certified_receipt(row, verified):
    # A later fetch may certify the same transaction at a different checkpoint.
    # Never expose either checkpoint field from the application journal.
    receipt = dict(row)
    for key in ("ledger_root", "ledger_version"):
        receipt[key] = verified[key]
    if canonical(receipt) != canonical(verified):
        raise ValueError("receipt differs from certified execution")
    return verified


def expiry_proof(private, pin, waypoint, tx, ident):
    # The cancelling signer archived this proof. Give the offline reader only
    # the public origin and the evidence, never a path to signing credentials.
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("deployment.json", "pin.json", tx + ".proof"):
            source = private / "owner0" / name
            if source.is_symlink() or not source.is_file():
                raise ValueError("invalid proof file")
            with source.open("rb") as f:
                data = f.read(8_388_608)
            if len(data) == 8_388_608:
                raise ValueError("evidence budget")
            (Path(tmp) / name).write_bytes(data)
        return attest("offline", Path(tmp), pin, waypoint, tx, ident)


def review(folder, *, certified=None, boundary_seats=7):
    assert folder.parent == ROOT and not folder.is_symlink()
    private = STATE / "private" / folder.name
    pin = read(folder / "pin.json")
    waypoint = read(folder / "deployment.json")["anchor"]["waypoint"]
    audit = attest("audit", private, pin, waypoint)
    history = audit["history"]
    receipts = read(folder / "receipts.json")
    verify_rows(history, receipts, read(folder / "wallet.json"))
    assert len(audit["tips"]) == 7 and audit["status"] == "VERIFIED"
    roster = read(folder / "roster.json")
    assert len(set(roster.values())) == len(roster) == 9
    terms_by_id = {}
    for bundle in read(folder / "orders.json"):
        terms = bundle["terms"]
        n = terms["job"]["index"]
        assert terms["job"] == demand(n)
        for who in ("A", "D", terms["provider"]):
            key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(roster[who]))
            key.verify(
                bytes.fromhex(bundle["signatures"][who]),
                canonical(["Libra2/X/purchase/1", pin, who, terms]),
            )
        terms_by_id[digest(["Libra2/X/purchase/1", pin, n])] = terms
    assert len(terms_by_id) == 6
    reader = private / "actor-G"
    db = private / "actor-consumer" / "records.db"
    with sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True) as conn:
        actual = {
            k: json.loads(v) for k, v in conn.execute("SELECT id,value FROM records")
        }
    expected = {}
    for row in receipts:
        ident = row["id"]
        order = terms_by_id[ident]
        assert digest(order) == row["artifact"] and order["category"] == row["service"]
        assert order["provider"] == {1: "B", 2: "C"}[row["provider"]]
        tx = row["tx_hash"]
        expired = row["status"] == "EXPIRED"
        proof = (
            expiry_proof(private, pin, waypoint, tx, ident)
            if expired
            else attest("offline", reader, pin, waypoint, tx, ident)
        )
        checked = certified_receipt(row, proof)
        if certified is not None:
            certified.append((checked, order["price"] + 150_000))
        if expired:
            assert checked["principal"] == 0
            continue
        assert order["price"] == checked["amount"]
        effect = consume(row["service"], order["job"], order["artifact"])
        expected[ident] = dict(tx=tx, artifact=row["artifact"], effect=effect)
    assert actual == expected and len(actual) == 5
    events = read(folder / "events.json")
    timeline = [e["event"] for e in events]
    assert (
        timeline.index("lost acknowledgement")
        < timeline.index("planner vanished")
        < timeline.index("quorum restored")
        < timeline.index("replacement")
    )
    assert any(
        e["event"] == "boundary" and len(e["before"]) == boundary_seats and e["before"] == e["after"]
        for e in events
    )
    assert timeline.count("quarantined") == 1 and timeline.count("applied") == 5
    trace = read(folder / "consensus.json")
    assert trace["common"] > 0 and all(
        len({int(v[0], 16) for v in r["replicas"].values()}) == 1
        for r in trace["rounds"]
    )
    print(
        json.dumps(
            {
                "folder": folder.name,
                "verified": len(receipts),
                "effects": len(actual),
                "vault": history["vault"],
                "gas": sum(history["gas"]),
                "tips": len(audit["tips"]),
            }
        )
    )
    return audit


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("checks must be enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("run", nargs="?")
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    if args.run:
        root = ROOT / args.run
    else:
        root = max(
            p.parent
            for p in ROOT.glob("z-x-explore-*/audit.json")
            if (p.parent / "orders.json").exists()
        )
    result = review(root)
    if args.export:
        with args.export.open("x") as f:
            json.dump(result, f, indent=2)
