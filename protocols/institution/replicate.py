"""Repeat XI on disjoint deployments, keeping the original harness unchanged."""

import json, random, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import NormalDist
from math import ceil

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "independent"))
import study as s


def plan():
    rng = random.Random(120029)
    return [(n, m) for n in (1200, 1201) for m in rng.sample(s.ARMS, 12)] + [
        (1202, m) for m in s.CONTROLS
    ]


if __name__ == "__main__":
    s.plan = plan
    s.FOLDER.mkdir(exist_ok=True)
    z = NormalDist().inv_cdf(1 - 0.025 / 33) + NormalDist().inv_cdf(0.8)
    (s.R / "power.json").write_text(
        json.dumps({str(f): ceil((z * 0.264 / (f * 1.103)) ** 2) for f in (0.10, 0.03)})
    )
    if "--report" not in sys.argv:
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(s.execute, plan()))
    result = s.report()
    from schedules import check

    check()
    if result["successful"] != len(plan()):
        sys.exit(1)
