"""Run detached positive and rejection controls against real private lab evidence."""

import json, os, sys, shutil, tempfile
from pathlib import Path
from effects import proof, verify, readproof, check
from conformance import refuse
from channel import load


def grid(source, foreign):
    results = {}
    c = load(source / "anchor.json")
    other = load(foreign / "anchor.json")
    h = load(source / "handoff.json")["h"]
    h2 = load(foreign / "boundary-proof.json")["control"]
    check(c["pin"] != other["pin"] and h != h2)
    proof(source, c, h, False)
    proof(foreign, other, h2, False)
    lib = Path(os.environ["V"]) / "blst.dylib"
    raw = (source / "proofs" / (h + ".bcs")).read_bytes()
    outsider = (foreign / "proofs" / (h2 + ".bcs")).read_bytes()

    def py(data, pin, wp, tx, mod):
        verify(data, wp, tx, pin, mod, lib)

    def both(d, pin, wp, tx, mod):
        decoded = readproof(d, pin, wp, tx, False)
        check(decoded["module"] == mod + "::lot" and decoded["success"])

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        for n in ("deployment.json", "pin.json"):
            shutil.copyfile(source / n, d / n)
        (d / "proofs").mkdir()
        for label, data, pin, wp, tx, mod in [
            ("truncated", raw[:-1], None, None, None, None),
            ("trailing", raw + b"\0", None, None, None, None),
            ("empty", b"", None, None, None, None),
            ("foreign-proof", outsider, None, None, h2, None),
            ("wrong-hash", raw, None, None, h2, None),
            ("wrong-waypoint", raw, None, other["waypoint"], None, None),
            ("wrong-pin", raw, other["pin"], None, None, None),
            ("wrong-publisher", raw, None, None, None, other["addresses"]["publisher"]),
        ]:
            args = (
                pin or c["pin"],
                wp or c["waypoint"],
                tx or h,
                mod or c["addresses"]["publisher"],
            )
            (d / "proofs" / (args[2] + ".bcs")).write_bytes(data)
            refuse(both, d, *args)
            refuse(py, data, *args)
            results[label] = "rejected by both"
    return results


if __name__ == "__main__":
    print(json.dumps(grid(*[next(Path(d).glob("z-x-*")) for d in sys.argv[1:]])))
