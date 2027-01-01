"""Empty-directory replacement. No principal wallet, previous journal or key."""

import time, sys
from pathlib import Path
from effects import *
from channel import save, load


def run():
    root = Path.cwd()
    (root / "proofs").mkdir()
    c = load("trust.json")
    intent = load("intent.json")
    t = intent["t"]
    check(c["pin"] == t["pin"] and c["addresses"]["publisher"] == t["publisher"])
    v, m = proof(root, c, intent["before"])
    check(v["version"] == t["version"])
    e = agree(m, t)
    check(commit(e) == intent["commitment"])
    # An older complete table cannot clear a more recent obligation.
    check(second("recover", [e, m]) == recover(e, m) == "unknown")
    save(
        "pending-state.json",
        dict(state="unknown", reserved=e["lock"], alternateRoute=False),
    )
    for _ in range(10):
        try:
            tx, end = proof(root, c, intent["h"])
            break
        except ValueError:
            time.sleep(0.5)
    else:
        raise ValueError("unverified purchase remains encumbered")
    args = [
        "20" + a if isinstance(a, str) else a.to_bytes(8, "little").hex()
        for a in e["args"]
    ]
    check(
        tx["version"] > v["version"]
        and tx["payer"] == t["worker"]
        and tx["function"] == "backed"
        and tx["args"] == args
        and tx["sequence"] == t["sequence"]
        and 0 <= tx["gas"] <= e["gasMax"]
    )
    check(
        (root / "proofs" / (intent["h"] + ".bcs"))
        .read_bytes()[9:]
        .startswith(bytes.fromhex(raw(e)))
    )
    check(second("recover", [e, end]) == recover(e, end) == "retained")
    open_ids = [
        j["id"] for j in end["jobs"] if j["root"] == t["root"] and j["state"] < 4
    ]
    check(t["id"] in open_ids)
    check(one(end["people"], "id", t["root"])["gross"] == 1000000 - e["rootLeft"])
    save(
        "replacement.json",
        dict(
            effect=e,
            commitment=commit(e),
            proof=intent["h"],
            version=tx["version"],
            gas=tx["gas"],
            unexported=open_ids,
            decision="retain",
            resubmit=False,
            clearance=False,
        ),
    )


if __name__ == "__main__":
    run()
