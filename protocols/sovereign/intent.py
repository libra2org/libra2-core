"""Evidence query for completed drills. Trust only independently replayed records.
No command here can sign, broadcast or change an account.
"""

from dataclasses import dataclass
from enum import Enum


class State(str, Enum):
    DRAFT = "DRAFT"
    PREPARED = "PREPARED"
    AUTHORIZED = "AUTHORIZED"
    RESERVED = "RESERVED"
    SUBMITTED = "SUBMITTED"
    ORDERED = "ORDERED"
    EXECUTED = "EXECUTED"
    FINALIZED = "FINALIZED"
    CONSUMED = "CONSUMED"
    RECONCILED = "RECONCILED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"
    REFUNDED = "REFUNDED"
    DISPUTED = "DISPUTED"
    QUARANTINED = "QUARANTINED"


# Explicit evidence labels. An authenticated execution proof subsumes the
# preceding ordering and submission stages without fabricating timestamps.
EDGES = {
    State.DRAFT: {"terms": State.PREPARED},
    State.PREPARED: {
        "consent": State.AUTHORIZED,
        "refusal": State.REJECTED,
        "withdraw": State.CANCELLED,
    },
    State.AUTHORIZED: {"outbox": State.RESERVED},
    State.RESERVED: {"admission": State.SUBMITTED},
    State.SUBMITTED: {"ordering": State.ORDERED},
    State.ORDERED: {"execution": State.EXECUTED},
    State.EXECUTED: {"proof": State.FINALIZED},
    State.FINALIZED: {"applied": State.CONSUMED, "bad_delivery": State.DISPUTED},
    State.CONSUMED: {"balanced": State.RECONCILED},
}
LOCKED = (
    State.RESERVED,
    State.SUBMITTED,
    State.ORDERED,
    State.EXECUTED,
    State.QUARANTINED,
)
for current in LOCKED:
    EDGES.setdefault(current, {}).update(
        unknown=State.QUARANTINED,
        expiry_proof=State.EXPIRED,
        historical_proof=State.FINALIZED,
    )
# REFUNDED deliberately has no native edge. Expiring an unpaid claim releases
# a local reservation. The vault did not disburse a refund transfer.


@dataclass(frozen=True)
class Progress:
    state: State = State.DRAFT

    def advance(self, event):
        next_state = EDGES.get(self.state, {}).get(event)
        if next_state is None:
            raise ValueError("incompatible evidence")
        return Progress(next_state)


def describe(root, proof, certified):
    from audit import read

    records = read(root / "events.json")
    items = []
    for row, maximum in sorted(certified, key=lambda r: r[0]["version"]):
        ident = row["id"]
        match = [x for x in records if x.get("id") == ident]
        signed = next(x for x in match if x["event"] == "reserved")
        committed = next(x for x in proof["history"]["events"] if x["id"] == ident)
        expired = row["status"] == "EXPIRED"
        if signed["principal"] != maximum:
            raise ValueError("reservation differs from signed terms")
        if not expired and signed["tx_hash"] != row["tx_hash"]:
            raise ValueError("unapproved envelope")
        if row["version"] != committed["version"]:
            raise ValueError("unmatched proof")
        path = ["terms", "consent", "outbox"]
        if any(x["event"] == "pending" for x in match):
            path.append("admission")
        if any(x["event"] in ("quarantined", "lost acknowledgement") for x in match):
            path.append("unknown")
        path += (
            ["expiry_proof"] if expired else ["historical_proof", "applied", "balanced"]
        )
        progress = Progress()
        states = [progress.state.value]
        for event in path:
            progress = progress.advance(event)
            states.append(progress.state.value)
        items.append(
            dict(
                intent_id=ident,
                states=states,
                authorized=dict(
                    version=row["generation"],
                    digest=row["permit_digest"],
                    asset=row["asset"],
                    maximum=maximum,
                    artifact=row["artifact"],
                    service=row["service"],
                    provider=row["provider"],
                    expiry=row["expiry"],
                ),
                signed_envelope=signed["tx_hash"],
                submitted=([row["tx_hash"]] if expired else [signed["tx_hash"]]),
                finalized=dict(
                    tx=row["tx_hash"],
                    version=row["version"],
                    block=committed["block"],
                    write=row["write_hash"],
                    proof_root=row["ledger_root"],
                    proof_version=row["ledger_version"],
                ),
                economic_effect=dict(
                    principal=row["principal"],
                    gas=row["gas"],
                    service=row["amount"],
                    verification=row["verification"],
                    coordination=row["coordination"],
                ),
                unresolved=[],
                next_action="ARCHIVE",
                consumer_rows=0 if expired else 1,
            )
        )
    return items


if __name__ == "__main__":
    import json
    import sys
    from contextlib import redirect_stdout
    from audit import ROOT, review

    if not __debug__:
        raise RuntimeError("checks disabled")
    folder = max(
        p.parent
        for p in ROOT.glob("z-x-explore-*/audit.json")
        if (p.parent / "orders.json").exists()
    )
    with redirect_stdout(sys.stderr):
        certified = []
        proof = review(folder, certified=certified)
        items = describe(folder, proof, certified)
    if len(sys.argv) > 1:
        items = [row for row in items if row["intent_id"] == sys.argv[1]]
        if not items:
            raise SystemExit(
                "Unknown intent in this deployment. Preserve unresolved funds."
            )
    print(json.dumps(items, indent=2))
