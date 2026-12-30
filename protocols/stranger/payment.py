"""Verify one paid workshop claim against locally pinned context and expected terms."""

import json
import sys
from pathlib import Path
from portable import verify
from reconcile import decode
from channel import require, word, load


def payment(raw, expect, library):
    for k in ("hash", "publisher", "seller", "pin", "payer", "terms", "id", "charter"):
        word(expect[k])
    tx = verify(
        raw,
        expect["waypoint"],
        expect["hash"],
        expect["pin"],
        expect["publisher"],
        library,
    )
    require(tx["version"] >= expect["minVersion"] and tx["method"] == "consume")
    require(
        tx["sender"] == expect["payer"]
        and tx["args"][1:3] == ["20" + expect["id"], "20" + expect["terms"]]
    )
    m = decode(tx["market"])
    require(m["pin"] == expect["pin"] and m["charter"] == expect["charter"])
    j = m["jobs"][expect["id"]]
    require(j["state"] == 3 and j["price"] - 10000 == expect["net"])
    require(int.from_bytes(bytes.fromhex(tx["args"][3]), "little") == j["code"])
    require(
        all(
            j[k] == expect[k] for k in ("payer", "terms", "seller", "service", "a", "b")
        )
    )
    from hashlib import sha256

    terms = ["offer", expect["pin"], expect["id"], j["payer"], j["seller"]] + [
        str(j[k]) for k in ("service", "a", "b", "price")
    ]
    require(
        sha256(json.dumps(terms, separators=(",", ":")).encode()).hexdigest()
        == j["terms"]
    )
    return dict(
        earner=j["seller"],
        net=expect["net"],
        paidVersion=tx["version"],
        hash=expect["hash"],
        fee=tx["netFee"],
    )


if __name__ == "__main__":
    path, claim, library = sys.argv[1:]
    print(json.dumps(payment(Path(path).read_bytes(), load(claim), library)))
