"""Deterministic projections of verified records."""

from audit15 import *


def show(view):
    if view == "break-even":
        return load(R / "economics.json")
    keys = {
        "institution": "opening closing claims database",
        "treasury": "gas operating totalGas netAfterGas history stock",
        "memory": "memory",
        "succession": "claims aborts partition",
        "driver-loss": "disappearance collectionMs",
        "new-business": "receipts operating",
        "challenge": "challengeMs aborts verification",
        "interoperability": "channels combinations roleLanguages",
        "consensus": "partition database txs lockMs",
        "continuity": "collectionMs standby gas",
        "dissolution": "closing aborts",
    }
    return [
        {k: r[k] for k in ["name"] + keys[view].split()} for r in load(R / "audit.json")
    ]


if __name__ == "__main__":
    print(json.dumps(show(sys.argv[1]), indent=2))
