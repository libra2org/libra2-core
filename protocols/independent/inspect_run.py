"""A static local view is a convenience. Audit recomputes native evidence."""

import json
import os
import re
import sys
from pathlib import Path

import federation as f

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sovereign"))
from audit import read, review

root = Path(os.environ["R"]).resolve()
name = (root / "flagship").read_text().strip()
f.require(__debug__ and re.fullmatch("z-x-e2p1c1-[0-9]+", name))
folder = root / name
receipts = read(folder / "receipts.json")
events = read(folder / "events.json")
peers = read(folder / "peers.json")
history = read(folder / "audit.json")
if sys.argv[1] == "audit":
    review(folder, boundary_seats=4)
    f.require(peers["domain"] == read(folder / "pin.json"))
    for packet in read(folder / "portable.json")["facts"]:
        b = f.verify(packet, peers["peers"][packet["body"]["actor"]]["key"])
        f.require(b["domain"] == peers["domain"])
        if b["kind"] == "obligation":
            plan, r = json.loads(b["payload"])
            f.require(
                plan == read(folder / "orders.json")[0]
                and r["tx_hash"] == receipts[0]["tx_hash"]
            )
    f.require(min(t["signers"] for t in history["tips"]) >= 5)
    print(
        "Provider, verifier, coordination and network octas",
        *[
            sum(x[k] for x in receipts)
            for k in ("amount", "verification", "coordination")
        ],
        sum(history["history"]["gas"]),
    )
else:
    dest = root / "observatory.html"
    if not (root / "checksums.sha256").exists():
        stats = read(root / "factorial.json")
        data = {
            "Founder loss": [
                [e["seconds"], e["event"], e.get("connected", e.get("epoch", ""))]
                for e in events
            ],
            "Seven validators": [
                [x["replica"], x["epoch"], x["version"], x["signers"]]
                for x in history["tips"]
            ],
            "AgentBFT": [
                [
                    x["mode"],
                    x["block"],
                    round(x.get("tps", 0), 3),
                    x.get("timeouts", "failed"),
                ]
                for x in stats["rows"]
            ],
            "AgentWallet": [
                [x["service"], x["status"], x["principal"], x["gas"]] for x in receipts
            ],
            "ALink": [[k, "mTLS", "0.3.0"] for k in peers["peers"]],
            "Economy": [
                [k, round(x["net_per_demand"]), x["verifier"], x["unresolved"]]
                for k, x in read(root / "economics.json")["systems"].items()
            ],
            "Evidence": [[x["version"], x["status"], x["tx_hash"]] for x in receipts],
        }
        page = Path(__file__).with_name("view.html").read_text()
        dest.write_text(
            page.replace("__ROWS__", json.dumps(data).replace("<", "\\u003c"))
        )
    f.require(dest.is_file())
    print(dest)
