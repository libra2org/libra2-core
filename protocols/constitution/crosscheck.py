"""Swap real settlement envelopes across two independently pinned deployments."""

from pathlib import Path
import json
import os
import sys

from audit20 import load, ok, readproof, verify
import re


def read(base):
    name = (base / "trial").read_text().strip()
    ok(re.fullmatch("z-x-e2p1c1-[0-9]+", name))
    root = base / name
    c = load(root / "anchor.json")
    hashes = {x["label"]: x["hash"][2:] for x in load(root / "trace.json")}
    return root, c, hashes


def compare(base, peer):
    left, right = read(base), read(peer)
    for key in ("pin", "waypoint"):
        ok(left[1][key] != right[1][key], "same deployment")
    ok(left[1]["addresses"]["publisher"] != right[1]["addresses"]["publisher"])
    library = Path(os.environ["V"]) / "blst.dylib"
    count = 0
    cases = 0
    for (root, c, rows), (_, other, _) in ((left, right), (right, left)):
        for label in ("pay", "refund-bad", "timeout", "no-parties"):
            h = rows[label]
            ok(re.fullmatch("[0-9a-f]{64}", h))
            raw = (root / "proofs" / (h + ".bcs")).read_bytes()
            pub = c["addresses"]["publisher"]
            proof = verify(raw, c["waypoint"], h, c["pin"], pub, library)
            ok(
                readproof(root, c["pin"], c["waypoint"], h)["version"]
                == proof["version"]
            )
            cases += 1
            for anchor, pin, publisher in (
                (other["waypoint"], c["pin"], pub),
                (c["waypoint"], other["pin"], pub),
                (c["waypoint"], c["pin"], other["addresses"]["publisher"]),
            ):
                try:
                    verify(raw, anchor, h, pin, publisher, library)
                except ValueError:
                    count += 1
                else:
                    raise ValueError("foreign proof accepted")
    return dict(valid=cases, rejected=count)


if __name__ == "__main__":
    root = Path(os.environ["V"]) / "runs"
    ok(re.fullmatch(r"[a-zA-Z0-9_-]+", sys.argv[1]))
    peer = root / sys.argv[1]
    ok(not peer.is_symlink() and not any(p.is_symlink() for p in peer.rglob("*")))
    print(json.dumps(compare(Path(os.environ["R"]), peer), indent=2))
