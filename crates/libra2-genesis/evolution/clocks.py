"""Randomized, serial deployment campaign. A failed attempt is a permanent record."""

from pathlib import Path
import os, sys, time, subprocess as sp, json, statistics as st, random
from economy import (
    Cell,
    R,
    V,
    mono,
    put,
    load,
    order,
    serve,
    board,
    local,
    inspect,
    audit,
    bind,
    apply,
    manufacture,
    plan,
)

root = R / "timings"
reg = load(R / "native-registry.json")


def cost(elapsed, gas, capital, sigs):
    return 0.025 * elapsed + 0.0001 * gas + 0.0005 * capital + 0.001 * sigs


def run_ix(block, arm):
    c = Cell(
        "timing",
        (
            arm
            if arm in ("direct", "replicated")
            else "direct" if arm == "local" else "native"
        ),
    )
    try:
        c.setup()
        b = mono()
        latencies = []
        for i in [4 * block, 4 * block + 2]:
            t = mono()
            # Identical pair of rectangles and cutter for all IX enforcement arms.
            offer = order(
                i,
                True,
                local=2 if arm == "local" else 14,
                overhead=0.25 if arm == "standing" else 5,
            )
            action = plan(c, offer)
            if arm == "local":
                assert action == "local"
                for row in offer["rows"]:
                    local(c, row)
            else:
                assert action in ("pool", "form")
                rows, art = bind(c, offer, action, arm == "individual")
                manufacture(c, rows, art)
                if arm == "individual":
                    c.tx("deliver", rows)
                for row in rows:
                    apply(c, row, art)
                if arm == "individual":
                    for row in rows:
                        c.tx("pay", [row])
                else:
                    c.tx("pay", rows)
            latencies.append((mono() - t) / 1000)
        assert bool(c.b["org"]) == (arm == "standing")
        if c.b["org"]:
            assert "wind" in board(c, 5)
            c.tx("wind")
            c.tx("close")
        end = mono()
        c.finish()
        elapsed = (mono() - c.started) / 1000
        ev = load(c.out / "proof.json")[0]["events"]
        ts = c.timings
        gas = sum(e.get("gas", 0) for e in ev)
        sigs = sum(len(e["packet"][1]) + len(e.get("replicas", {})) for e in ev)
        capital = sum(
            i["escrow"] * (j["end"] - i["end"]) / 1000 for i, j in zip(ts, ts[1:])
        )
        assert c.b["escrow"] == 0 and len(c.bundles) + len(c.local) == 4
        return dict(
            folder=c.name,
            orders=4,
            setup=(b - c.started) / 1000,
            seconds=(end - b) / 1000,
            full_seconds=elapsed,
            verification=elapsed - (end - c.started) / 1000,
            signatures=sigs,
            gas=gas,
            approval=sum(t["approval_ms"] for t in ts),
            capital_per=capital / 4,
            cost=cost(elapsed, gas, capital, sigs),
            latencies=latencies,
            load=os.getloadavg()[0],
        )
    finally:
        c.close()


def run(blocks):
    root.mkdir(exist_ok=True)
    for i in blocks:
        for arm in reg["plan"][i]:
            f = root / f"{i}-{arm}.json"
            if f.exists():
                continue
            assert not any((V / "active").iterdir())
            print(time.ctime(), i, arm, flush=True)
            t = mono()
            put(
                f,
                dict(
                    failed=True, reason="in progress or interrupted", arm=arm, block=i
                ),
            )
            try:
                if arm == "prior":
                    prev = Path(__file__).resolve().parent.parent / "enterprise"
                    sp.run(
                        [
                            sys.executable,
                            "-B",
                            "-c",
                            """from performance import *
c=Cell('ixcontrol','native')
try:put(R/'timings'/sys.argv[2],operate(c,int(sys.argv[1]),False,1))
finally:c.close()
""",
                            str(i),
                            f.name,
                        ],
                        cwd=prev,
                        check=True,
                    )
                    row = load(f)
                else:
                    row = run_ix(i, arm)
            except Exception as exc:
                import traceback

                traceback.print_exc()
                row = dict(
                    failed=True,
                    seconds=(mono() - t) / 1000,
                    reason=repr(exc)[:420],
                    load=os.getloadavg()[0],
                )
            row.update(arm=arm, block=i)
            put(f, row)
    if 0 in blocks:
        prices = {}
        for arm in ("direct", "replicated", "individual", "batch", "standing"):
            row = load(root / f"0-{arm}.json")
            assert not row.get("failed"), row
            prices["native" if arm == "individual" else arm] = max(
                1, round(100 * row["cost"] / 4)
            )
        prices["source"] = (
            "timings/0-*.json, cold to audited termination, cents per demand, four outputs"
        )
        put(R / "science-rates.json", prices)
        print(prices)


if __name__ == "__main__":
    if sys.argv[1] == "pilot":
        run([0])
    elif sys.argv[1] == "run":
        run(range(1, 7))
