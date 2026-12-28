"""Read-only salvage of a failed local trial. Never edit its original state."""

from runtime import R, V, EXE, load, put, sp, sandbox, L, sys
from check import audit
import sqlite3, json, shutil


def recover(err):
    stamp = err["start"]
    paths = [
        x
        for x in R.glob("ev-market-*")
        if stamp <= int(x.name.split("-")[-1]) < err["end"]
        and not (x / "resources.json").exists()
    ]
    # Distinguish other shards by anchor in a parallel batch.
    if err["row"][3] == "native":
        paths = [
            x
            for x in paths
            if load(V / "private" / x.name / "deployment.json")["anchor"]["chain"] == 4
        ]
    assert len(paths) == 1, paths
    original = paths[0]
    d = V / "private" / original.name
    transitions = [x for x in load(original / "events.json") if x["event"] == "final"]
    x = dict(
        folder=original.name,
        wall=(err["end"] - stamp) / 1e9,
        revisions=len(transitions),
        released=0,
        applied=0,
        held=0,
        storage=sum(f.stat().st_size for f in d.rglob("*") if f.is_file()),
    )
    if not transitions:
        assert not list((d / "public").glob("tx-*"))
        return x
    out = R / "partial" / d.name
    out.mkdir(parents=True, exist_ok=True)

    def retain(name, value):
        if (out / name).exists():
            assert load(out / name) == value
        else:
            put(out / name, value)

    for filename in ("deployment.json", "pin.json"):
        retain(filename, load(original / filename))
    waypoint = load(out / "deployment.json")["anchor"]["waypoint"]
    log = sp.check_output(
        sandbox(L / "offline.sb", EXE, "audit", d, waypoint), timeout=300
    )
    proof = [json.loads(x) for x in log.splitlines() if x.startswith(b"{")]
    retain("proof.json", proof)
    for role in ("plant", "consumer", "custody"):
        with sqlite3.connect(
            (d / role / "owner.sqlite").as_uri() + "?mode=ro&immutable=1", uri=True
        ) as db:
            for prefix, suffix in (("material/", ""), ("batch/", "-journal")):
                if role == "consumer" and suffix:
                    continue
                retain(
                    role + suffix + ".json",
                    [
                        json.loads(r[0])
                        for r in db.execute(
                            "SELECT v FROM journal WHERE k LIKE ? ORDER BY k",
                            (prefix + "%",),
                        )
                    ],
                )
    b = audit(out)
    assert len(transitions) == b["rev"]
    held = elapsed = capital = 0
    for e, t in zip(proof[0]["events"], transitions):
        assert t["revision"] == e["revision"] and t["amount"] == e["escrow"]
        capital += held * (t["seconds"] - elapsed)
        held, elapsed = t["amount"], t["seconds"]
    x.update(
        released=10 * sum(t["op"] == "reserve" for t in transitions),
        held=b["escrow"],
        applied=sum(j["applied"] for j in b["jobs"]),
        gas=sum(e["gas"] for e in proof[0]["events"]),
        unit_seconds=capital,
        cash=b["cash"],
    )
    return x


if __name__ == "__main__":
    report = {f.name: recover(load(f)) for f in sorted(R.glob("failure-*.json"))}
    print(report)
    if (R / "attempts.json").exists():
        assert load(R / "attempts.json") == report
    else:
        put(R / "attempts.json", report)
