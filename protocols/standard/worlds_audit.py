"""Check authorized orders, an included abort, absent booking and the final cash bridge."""

from effects import *
from channel import load
from roles import normalize
from ledger22 import SUPPLY


def worlds(root):
    c = load(root / "anchor.json")
    trail = load(root / "boundary-proof.json")
    missing, stale, control = [
        load(root / (n + ".json")) for n in ("east0", "west0", "west1")
    ]
    ag = {}
    for x in (missing, stale, control):
        before, m = proof(root, c, x["before"], False)
        e = agree(m, x["t"])
        check(x["commitment"] == commit(e) and before["version"] == x["t"]["version"])
        ag[x["h"]] = e
    suspended, state = proof(root, c, trail["revocation"], False)
    check(
        suspended["function"] == "suspend"
        and suspended["payer"] == stale["t"]["root"]
        and one(state["grants"], "agent", stale["t"]["worker"])["revoked"]
    )
    h = stale["h"]
    abort = readproof(root, c["pin"], c["waypoint"], h)
    check(
        not abort["success"] and "MoveAbort" in abort["execution"] and abort["gas"] > 0
    )
    check(
        abort["payer"] == stale["t"]["worker"]
        and abort["sequence"] == stale["t"]["sequence"]
    )
    check(
        (root / "proofs" / (h + ".bcs"))
        .read_bytes()[9:]
        .startswith(bytes.fromhex(raw(ag[h])))
    )
    tx, m = proof(root, c, control["h"], False)
    check(suspended["version"] < abort["version"] < tx["version"])
    check(
        (root / "proofs" / (control["h"] + ".bcs"))
        .read_bytes()[9:]
        .startswith(bytes.fromhex(raw(ag[control["h"]])))
    )
    check(recover(ag[control["h"]], m) == "retained")
    (job,) = m["jobs"]
    check(job["expires"] - 40 > missing["t"]["expiry"])
    check(job["id"] not in (stale["t"]["id"], missing["t"]["id"]))
    users = load(root / "verified-users.json")
    check(not any(row["hash"] == "0x" + missing["h"] for row in users))
    check([row["hash"] for row in users if not row["success"]] == ["0x" + h])
    refunds = [r for r in users if r["function"] == "refund"]
    (refund,) = refunds
    v, end = proof(root, c, refund["hash"][2:], False)
    check(
        recover(ag[control["h"]], end)
        == second("recover", [ag[control["h"]], end])
        == "refunded"
    )
    last = users[-1]
    check(last["function"] == "collect")
    r, final = proof(root, c, last["hash"][2:], False)
    check(
        final == normalize(load(root / "final.json"))
        and not any(final[k] for k in ["escrow", "bonds", "contingent"])
    )
    check(sum(p["gross"] for p in final["people"]) == ag[control["h"]]["lock"])
    check(
        sum(x["earned"] for x in final["bids"])
        == sum(x["drawn"] for x in final["bids"])
        == control["t"]["fee"]
    )
    native = sum(load(root / "balances.json").values())
    fees = sum(x["gas"] for x in users)
    locked = sum(final[k] for k in ("vault", "protected", "bonds", "reserve"))
    check(native + fees + locked == SUPPLY)
    seats = load(root / "reconstruction.json")["relationships"]
    check(
        len(seats) == 7
        and all(s["users"] == len(users) for s in seats)
        and load(root / "consensus.json")["conflicts"] == 0
    )
    return dict(
        users=len(users),
        supply=SUPPLY,
        balances=native,
        gas=fees,
        vaultAndReserves=locked,
        expired=missing["t"]["expiry"],
        boundary=job["expires"] - 40,
        abortedGas=abort["gas"],
        abortedAt=abort["version"],
        refundedAt=v["version"],
        claim=control["t"]["fee"],
        gross=ag[control["h"]]["lock"],
        pending=0,
    )
