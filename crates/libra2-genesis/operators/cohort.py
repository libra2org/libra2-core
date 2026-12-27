"""Pilot-gated, precommitted paired trials. Run one deployment at a time."""

import traceback
from trial import *
from itertools import product
from statistics import mean
from collections import Counter


def hashes():
    return {
        p: hashlib.sha256((HERE / p).read_bytes()).hexdigest()
        for p in [
            "allocation.py",
            "trial.py",
            "worker.py",
            "runtime.py",
            "check.py",
            "cohort.py",
        ]
    }


def protocol():
    path = R / "protocol.json"
    if not path.exists():
        pilot = {}
        for kind in KINDS:
            prior = [
                p.parent
                for p in R.glob("op-regime-pilot0-" + kind + "-learn-*/proof.json")
            ]
            assert prior, "run pilot first"
            d = sorted(prior)[-1]
            b = audit(d)
            pilot[kind] = [d.name, load(d / "events.json")[-1]["seconds"], b["rev"]]
        # Fixed budget after pilot. No outcome-dependent replication.
        cases = ["regime"] if pilot["native"][1] > 15 else ["regime", "independent"]
        m = dict(
            hypothesis="standby pays under independent loss, less under common outages. enforceability has no imputed surplus",
            pilot=pilot,
            excluded=["pilot0"],
            worlds=["blind" + str(i) for i in range(10)],
            cases=cases,
            methods=KINDS,
            arms=ARMS,
            simulation=CASES,
            generator="sha256 of 050/case/world/window. 3 arrivals of 10 jobs. Contiguous stock and balances. Windows 0 and 1 have 10 percent shared risk, last has 90 percent. 40 percent primary hazard. Planner termination at second cut.",
            scoring="net value per released order. Duration charged to final clearance. Late after 35 s. Per order 2 stock, 2 scrap, 4 unmet, .08 per second waiting. Plus opportunity cost, .08 per second shift, .02 driver CPU second, .01 planner second, .015 second reserve duration.",
            planning_seconds=2,
            threshold=0.25,
            quality="zero incorrect effects and at least as many on time",
            intervals="paired world Student, family 0.05 Bonferroni for 12 contrasts per case. Two policy changes x three mechanisms and native against both alternatives x three policies.",
            stopping="fixed 10 worlds per case for estimation. Pilot duration restricts live scenarios before evaluation. No interim expansion. All interruptions retained. Rerun identical arrivals after abort, stop after four failed attempts for manual diagnosis.",
            hashes=hashes(),
            at=now(),
            load=os.getloadavg(),
        )
        put(path, m)
    m = load(path)
    assert m["hashes"] == hashes(), "frozen files changed"
    return m


def run():
    m = protocol()
    for case in m["cases"]:
        for wi, world in enumerate(m["worlds"]):
            jobs = list(product(KINDS, ARMS))
            random.Random(573 + wi).shuffle(jobs)
            for kind, arm in jobs:
                label = "-".join([case, world, kind, arm])
                done = R / (label + ".done")
                if done.exists():
                    audit(R / load(done)["name"])
                    continue
                for trial_id in range(4):
                    start = now()
                    try:
                        target = trial(kind, arm, world, case)
                        put(
                            done,
                            dict(
                                name=target.name,
                                start=start,
                                end=now(),
                                load=os.getloadavg(),
                            ),
                        )
                        break
                    except (Exception, AssertionError):
                        error = traceback.format_exc()
                        print("INTERRUPTED", label, error[-280:], flush=True)
                        put(
                            R / (label + "-" + str(start) + ".failure"),
                            dict(start=start, end=now(), error=error),
                        )
                        if "operator shutdown" in error or trial_id == 3:
                            raise
                        time.sleep(1)
            print("matched", world, flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        print(protocol())
    else:
        run()
