"""Inventory interrupted trial deployments, including a timed-out submission.
No retry reuses an enrollment, gas key, approval or asset from these cells.
"""

import subprocess as sp, json
from runtime import V, R, load, EXE, L, sandbox, put


def inspect_interrupted():
    results = []
    for f in sorted(R.glob("interrupt-*.json")):
        case = load(f)
        root = V / "private" / case["folder"]
        entry = dict(folder=root.name, seconds=case["seconds"], trial=case["task"])
        tx = list(root.glob("owner*/signed-*.bcs"))
        entry["outbox"] = len(tx)
        if tx:
            pin = load(root / "deployment.json")["anchor"]["waypoint"]
            proc = sp.run(
                sandbox(L / "offline.sb", EXE, "audit", root, pin),
                capture_output=True,
                timeout=200,
            )
            if proc.returncode and b"Error: terminal" in proc.stderr:
                proc = sp.run(
                    sandbox(L / "offline.sb", EXE, "audit-unopened", root, pin),
                    capture_output=True,
                    timeout=200,
                )
            assert not proc.returncode, proc.stderr[-320:]
            db = [json.loads(x) for x in proc.stdout.splitlines() if x.startswith(b"{")]
            assert len(db) == 8 and all(d["status"] == "PASS" for d in db[1:])
            events = db[0]["events"]
            assert all(
                e["packet"][0][4] in ("open", "admit") and e["escrow"] == 0
                for e in events
            )
            entry.update(
                databases=7,
                versions=[e["version"] for e in events],
                gas=sum(e["gas"] for e in events),
                signatures=sum(len(e["packet"][1]) for e in events),
                cash=db[0]["terminal"]["cash"],
            )
        else:
            assert not case["timings"]
            entry.update(
                databases=0,
                versions=[],
                gas=0,
                signatures=0,
                reason="No relay outbox, setup interrupted before approval",
            )
        results.append(entry)
    path = R / "interruptions.json"
    if path.exists():
        assert load(path) == results
    else:
        put(path, results)
    print(results)


if __name__ == "__main__":
    inspect_interrupted()
