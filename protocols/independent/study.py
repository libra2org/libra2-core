"""Preregistered 3 x 2 x 2 screen. Units of replication are fresh chains."""

import json
import os
import random
import re
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path

BASE = Path(__file__).resolve().parent
X = BASE.parent / "sovereign"
R = Path(os.environ["R"])
V = Path(os.environ["V"])
FOLDER = R / "factorial"
ARMS = ["e%dp%dc%d" % values for values in product(range(3), range(2), range(2))]
CONTROLS = ["rotation", "fixed", "inverted", "explore"]


def load(path):
    return json.loads(path.read_bytes())


def plan():
    rand = random.Random(110029)
    return [(n, m) for n in (1100, 1101) for m in rand.sample(ARMS, 12)] + [
        (1102, m) for m in CONTROLS
    ]


def execute(cell):
    n, m = cell
    dest = FOLDER / f"{n}-{m}.log"
    if dest.exists() or (FOLDER / "stop").exists():
        return
    with dest.open("xb") as log:
        result = subprocess.run(
            [sys.executable, "-B", X / "campaign.py", "trial", str(n), m],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    print(n, m, result.returncode, flush=True)


def cell_data(n, m):
    name = (FOLDER / f"{n}-{m}.log").read_text().splitlines()[0]
    if not re.fullmatch(f"z-x-{m}-[0-9]+", name):
        raise ValueError("no deployment")
    d = R / name
    row = load(d / "trial.json")
    if row["failed"]:
        return row
    assert row["completed"] == 12 and row["conflicts"] == 0 and row["common"] > 0
    records = load(d / "receipts.json")
    observed = load(d / "consensus.json")
    assert len({r["id"] for r in records}) == 12 and all(
        r["status"] == "FINALIZED" for r in records
    )
    assert sum(r["gas"] for r in records) == row["gas"]
    acquisitions = []
    packed = []
    decisions = 0
    for i in range(7):
        log = (V / "private" / name / f"v{i}.log").read_text(errors="replace")
        acquisitions.extend(
            int(x) for x in re.findall(r"ABFT_ACQUIRE round=\d+ us=(\d+)", log)
        )
        packed.extend(re.findall(r"ABFT_PACK selected=(\d+) deferred=(\d+)", log))
    if m in ARMS:
        assert bool(observed["pulls"]) == (m[3] == "1")
        assert bool(packed) == (m[5] == "1")
        if m[1] != "0":
            for ep, replicas in observed["snapshots"].items():
                for snap in replicas.values():
                    factors = snap["sample"]
                    prior = 4 if m[1] == "2" else 1
                    rank = sorted(
                        range(7),
                        key=lambda j: (
                            -(
                                (factors[j][0] + prior)
                                * 65536
                                // (sum(factors[j]) + 2 * prior)
                            ),
                            (j - int(ep)) % 7,
                        ),
                    )
                    if rank != snap["rank"]:
                        raise ValueError("rank mismatch")
                    addresses = re.findall("[0-9a-f]{64}", snap["seats"])
                    for event in observed["rounds"]:
                        if int(ep) != event["epoch"]:
                            continue
                        cycle, pos = divmod(event["round"] - 1, 9)
                        place = (
                            pos
                            if pos < 7
                            else 0
                            if pos == 7
                            else 1
                            if prior == 1
                            else 2 + cycle % 5
                        )
                        assert all(
                            int(reporter[0], 16) == int(addresses[rank[place]], 16)
                            for reporter in event["replicas"].values()
                        )
                        decisions += 1
            assert decisions
    row.update(
        acquisition_samples=len(acquisitions),
        mean_acquire_us=statistics.mean(acquisitions) if acquisitions else None,
        packing_calls=len(packed),
        deferred=sum(int(x[1]) for x in packed),
        checked_decisions=decisions,
        independent_proof_overhead=statistics.mean(
            r["proof_time"] - r["inclusion"] for r in records
        ),
    )
    return row


def report():
    rows = []
    for n, m in plan():
        try:
            rows.append(cell_data(n, m))
        except Exception as exc:
            rows.append(
                dict(
                    block=n,
                    mode=m,
                    failed=True,
                    error=type(exc).__name__ + str(exc)[:100],
                )
            )
    clean = [r for r in rows if not r["failed"]]
    effects = {}
    for position, levels in [(1, "12"), (3, "1"), (5, "1")]:
        for level in levels:
            key = "EPC"[(position - 1) // 2] + level
            delta = []
            for row in clean:
                m = row["mode"]
                if m not in ARMS or m[position] != level:
                    continue
                base = m[:position] + "0" + m[position + 1 :]
                peers = [
                    r for r in clean if r["mode"] == base and r["block"] == row["block"]
                ]
                if peers:
                    delta.append(
                        {
                            k: row[k] - peers[0][k]
                            for k in ("tps", "p95", "cpu", "timeouts")
                        }
                    )
            effects[key] = dict(
                comparisons=len(delta),
                mean={k: statistics.mean(x[k] for x in delta) for k in delta[0]}
                if delta
                else {},
            )
    data = dict(
        rows=rows,
        effects=effects,
        completed=sum(r["completed"] for r in clean),
        successful=len(clean),
        promote=False,
        limits="Two deployment blocks. Conditional screen only. No wire traffic, stream timing, P99 or non-inferiority qualification.",
    )
    (R / "factorial.json").write_text(json.dumps(data, indent=2))
    print(data["successful"], data["completed"], effects)
    return data


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("checks disabled")
    FOLDER.mkdir(exist_ok=True)
    if "--report" not in sys.argv:
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(execute, plan()))
    if report()["successful"] != len(plan()):
        raise SystemExit(1)
