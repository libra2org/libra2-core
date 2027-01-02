"""Finish the files of a run whose trading completed but whose consensus trace was too large for the 4 MB mailbox writer.

    python rebuild25.py <failed run name>      (R is a fresh run directory)

Every ledger fact is read again from the proofs the run saved. Nothing is executed. The failed run stays.
"""
import json, os, shutil, sys
from pathlib import Path
from lab25 import HERE, R, V, audit, check, load, readproof, save
sys.path.insert(0, str(HERE.parent / "standard"))
from extract import trace


def main(name):
    src = V / "runs" / name; old, = src.glob("z-x-*"); check(not (src / "trial").exists() and (src / "started").exists()); facts = load(old / "facts.json"); out = R / old.name; shutil.copytree(old, out)
    c = load(out / "anchor.json"); priv = V / "private" / old.name; trace(priv, out); rows = []
    for p in (out / "proofs").glob("*.bcs"):
        x = readproof(out, c["pin"], c["waypoint"], p.stem); rows.append(dict(hash="0x" + p.stem, sender=x["payer"], **{k: x[k] for k in ("sequence", "version", "args", "function", "gas", "success")}))
    audit(out, sorted(rows, key=lambda r: r["version"]))
    for f in priv.glob("person-*/actor.ndjson"): shutil.copyfile(f, out / (f.parent.name[7:] + "-actor.ndjson"))
    tries = [json.loads(s) for s in (out / "attempts.ndjson").read_text().splitlines()]; want = {r["n"]: r["outcome"] for r in tries if r["event"] == "expect"}; got = {r["n"]: r["outcome"] for r in tries if r["event"] == "got"}; check(want == got)
    save(out / "facts.json", dict(facts, kind=(src / "started").read_text().split()[0], charter="return", seconds=facts["finishedAfter"], attempts=len(want), rebuiltFrom=name))
    shutil.copyfile(src / "started", R / "started"); (R / "trial").write_text(out.name + "\n"); print("COMPLETE", name, len(rows), "proofs")


if __name__ == "__main__": main(sys.argv[1])
