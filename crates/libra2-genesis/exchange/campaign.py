"""Randomized matched deployment trials. No latent outcomes enter worker input."""

from runtime import Cell, load, put, mono, R, V, inspect
from trials import swap
from policies import verify
from pathlib import Path
import os, sys, hashlib, json, time, random, math, statistics, traceback

HERE = Path(__file__).resolve().parent
REG = R / "native-registry.json"
SUP = "CDE"
CAP = dict.fromkeys(SUP, 2)
MODES = ("direct", "replicated", "native")


def register():
    assert not REG.exists()
    seed = os.urandom(32).hex()
    rand = random.Random(seed)
    tasks = []
    for i in range(3):
        block = [["policy", i, k, a] for k in MODES for a in "BCDE"]
        block += [
            ["speed", i, "native", a]
            for a in ["serial", "parallel", "combined", "batch"]
        ]
        block.append(["speed", i, "direct", "batch"])
        rand.shuffle(block)
        tasks += block
    salt = V / "private" / "cohort.seed"
    if salt.exists():
        raise ValueError("refusing to replace a commitment")
    salt.write_text(seed)
    registry = dict(
        registered=time.time(),
        n=3,
        demands=4,
        unit="fresh deployment per arm and world. common history, draws, faults and frozen ceilings",
        estimand="Exploratory paired deltas only. N=3 cannot establish promotion. Require positive net on E minus B and C, no delivery reduction, no invalid executions.",
        scope="policy uses public signals after cut and independent observation histories. speed uses one primary loss and three primary successes in each world.",
        design="All cells including failures, at most two retries on infrastructure interruption. Report setup, verification and demand windows separately. No optional stopping.",
        targets=dict(dependencies=0.5, p95=0.4, incremental=0.35, capital=0.4),
        metrics="Completion window from demand before planning to last application or fenced refund. Capital from finalized escrow x interval until next finalization. Modeled cost 0.025 per wall second + 0.0001 per gas + 0.0005 per unit-second + 0.001 per signature, from deployment through final audit. Gross buyer benefit 30 per completion less primary or exercise payment, premium and 4 per waste. Increment vs direct batch.",
        intervals="95% percentile bootstrap, resample complete worlds, 4096 draws. Small descriptive cohort only. Empirical nearest rank p95.",
        seed_commitment=hashlib.sha256(seed.encode()).hexdigest(),
        schedule=tasks,
        source={
            p: hashlib.sha256((HERE / p).read_bytes()).hexdigest()
            for p in [
                "policies.py",
                "campaign.py",
                "worker.py",
                "runtime.py",
                "check.py",
                "plant.py",
            ]
        },
    )
    put(REG, registry)


def world(seed, section, i):
    rng = random.Random(seed + "/" + section + "/" + str(i))
    risk = dict(zip(SUP, rng.sample([0.12, 0.42, 0.78], 3)))
    hist = []
    for _ in range(24):
        s = rng.choice(SUP)
        failed = rng.random() < 0.55
        hist.append([failed, s, rng.random() > risk[s] if failed else None])
    if i == 1:
        risk["C"], risk["E"] = risk["E"], risk["C"]
    jobs = []
    lost = rng.randrange(4)
    outcomes = {}
    for k in range(4):
        k = str(k)
        jobs.append(
            dict(id=k, value=30, offers={"C": [1, 9], "D": [2, 6], "E": [1, 9]})
        )
        outcomes[k] = dict(
            B=int(k) != lost if section == "speed" else rng.random() > 0.55,
            **{s: section == "speed" or rng.random() > risk[s] for s in SUP}
        )
    signals = {
        s: round(min(1, max(0, risk[s] + rng.uniform(-0.25, 0.25))), 2) for s in SUP
    }
    return hist, jobs, outcomes, signals


def groups(rows, single):
    if rows:
        return [[t] for t in rows] if single else [rows]
    return []


def execute(c, seed, section, i, kind, arm):
    hist, jobs, outcomes, signals = world(seed, section, i)
    speed = section == "speed"
    single = speed and arm != "batch"
    c.setup("live")
    c.parallel = arm != "serial"
    start = mono()

    def propose(prior=None):
        p = c.call("planner", "plan", "B" if speed else arm, jobs, hist, CAP, 6, prior)
        a = p["assignment"]
        verify(jobs, CAP, 6, a, set(map(str, range(4))))
        c.log(
            "forecast",
            choice=a,
            estimates=p["estimates"],
            history=hist,
            jobs=[dict(job) for job in jobs],
        )
        return a

    proposed = propose()
    rows = []
    for j in jobs:
        n = int(j["id"])
        s = proposed[str(n)]
        rows.append([n, 0, n, 0, n + 16 * SUP.index(s), 0, 12, 6, *j["offers"][s]])
    plan_ms = mono() - start
    for g in groups(rows, single):
        if arm in ("serial", "parallel"):
            c.tx("reserve", g)
            c.tx("cut", g)
        else:
            c.tx("commission", g)
    choice = proposed
    if arm == "E":
        for j in jobs:
            j["signal"] = signals
        tick = mono()
        choice = propose(proposed)
        plan_ms += mono() - tick
        changes = []
        for t, j in zip(rows, jobs):
            k = j["id"]
            s = choice[k]
            if proposed[k] != s:
                changes.append((t, 2 + SUP.index(s), j["offers"][s][1]))
        if changes:
            c.tx("swap", *swap(c, changes))

    def won(t, s):
        return outcomes[str(t[0])][s]

    primary = [t for t in rows if won(t, "B")]
    alt = [t for t in rows if t not in primary]
    saved = [t for t in alt if won(t, choice[str(t[0])])]
    waste = [t for t in alt if t not in saved]

    def close(rs, attempt):
        for g in groups(rs, single):
            op = "finish_B" if attempt == 1 else "finish_C"
            c.queue("deliver start effect complete observe ack", g, attempt)
            c.record(op, g)
            c.tx(op, g)
            c.tx("apply", g)

    close(primary, 1)
    if alt:
        c.tx("tick", extra="3")
        for g in groups(alt, single):
            c.queue("fence", g)
            c.record("handoff", g)
            c.tx("handoff", g)
        close(saved, 2)
    if waste:
        c.tx("tick", extra="2")
        for g in groups(waste, single):
            c.queue("fence", g, 2)
            c.record("expire_cut", g)
            c.tx("expire_cut", g)
    end = mono()
    assert not c.b["escrow"] and sum(j["applied"] for j in c.b["jobs"]) == 4 - len(
        waste
    )
    assert all(
        j["supplier"] == SUP.index(choice[str(j["terms"][0])]) + 2 for j in c.b["jobs"]
    )
    c.finish()
    elapsed = (mono() - c.started) / 1000
    proof = load(c.out / "proof.json")[0]["events"]
    assert all(
        j["paid"]
        == (1 if j["terms"] in primary else j["supplier"] if j["terms"] in saved else 0)
        for j in c.b["jobs"]
    )
    capital = sum(
        a["escrow"] * (b["end"] - a["end"]) / 1000
        for a, b in zip(c.timings, c.timings[1:])
    )
    gas = sum(e.get("gas", 0) for e in proof)
    signatures = sum(len(e["packet"][1]) + len(e.get("replicas", {})) for e in proof)
    cost = 0.025 * elapsed + 0.0001 * gas + 0.0005 * capital + 0.001 * signatures
    gross = (4 - len(waste)) * 30 - 4 * len(waste) - (240 - c.b["cash"][0])
    return dict(
        folder=c.name,
        section=section,
        world=i,
        kind=kind,
        arm=arm,
        orders=4,
        purchase=proposed,
        assigned=choice,
        rescued=len(saved),
        on=4 - len(waste),
        swap=sum(a != choice[k] for k, a in proposed.items()),
        unresolved=c.b["escrow"],
        balances=c.b["cash"],
        gas=gas,
        signatures=signatures,
        full_seconds=elapsed,
        seconds=(end - start) / 1000,
        setup=(start - c.started) / 1000,
        verification=elapsed - (end - c.started) / 1000,
        planning_ms=plan_ms,
        dependencies=c.b["rev"] - 2,
        capital=capital,
        capital_per=capital / max(1, 4 - len(waste)),
        cost=cost,
        net=(gross - cost) / 4,
        load=os.getloadavg()[0],
        approval=sum(t["approval_ms"] for t in c.timings),
        submission=sum(t["submit_ms"] for t in c.timings),
        finality=sum(t["finality_ms"] for t in c.timings),
    )


def run(which):
    registry = load(REG)
    seed = (V / "private" / "cohort.seed").read_text()
    assert hashlib.sha256(seed.encode()).hexdigest() == registry["seed_commitment"]
    for path, d in registry["source"].items():
        assert hashlib.sha256((HERE / path).read_bytes()).hexdigest() == d, path
    for n, row in enumerate(registry["schedule"]):
        if which != "all" and row[0] != which:
            continue
        path = R / ("trial-%02d.json" % n)
        if path.exists():
            continue
        for retry in range(3):
            fail = R / ("interrupt-%02d-%d.json" % (n, retry))
            if fail.exists():
                continue
            c = Cell("cohort", row[2])
            try:
                out = execute(c, seed, *row)
                put(path, out)
                print(n, row, out["on"], out["seconds"], flush=True)
                break
            except Exception as exc:
                traceback.print_exc()
                put(
                    fail,
                    dict(
                        folder=c.name,
                        task=row,
                        error=repr(exc),
                        seconds=(mono() - c.started) / 1000,
                        timings=c.timings,
                        book=getattr(c, "b", None),
                    ),
                )
                if not isinstance(exc, (TimeoutError, RuntimeError, ConnectionError)):
                    raise
            finally:
                c.close()
        else:
            raise RuntimeError("retry limit")
    if all(
        (R / ("trial-%02d.json" % i)).exists() for i in range(len(registry["schedule"]))
    ):
        put(R / "cohort-opening.json", seed)


if __name__ == "__main__":
    if sys.argv[1] == "register":
        register()
    else:
        run(sys.argv[1])
