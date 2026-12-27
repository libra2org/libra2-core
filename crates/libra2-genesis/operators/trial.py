"""Online owner cohort. The supervisor discloses a single arrival window at a time."""

import random, statistics, math, resource
from runtime import *
from allocation import plan, quote
from check import load

KINDS = ["direct", "replicated", "native"]
ARMS = ["off", "fixed", "learn"]
CASES = [
    "quiet",
    "competition",
    "scarce",
    "independent",
    "correlated",
    "planner",
    "uncertain",
    "regime",
]
DEADLINE = 35.0


def arrivals(case, world, window):
    seed = int.from_bytes(
        hashlib.sha256(f"050/{case}/{world}/{window}".encode()).digest()[:8], "big"
    )
    r = random.Random(seed)
    risk = 5 if case == "quiet" else 40
    common = 90 if case == "correlated" or case == "regime" and window == 2 else 10
    jobs = []
    outside = [[], []]
    hazard = {}
    for k in range(10):
        i = window * 10 + k
        lanes = 6 if case == "competition" else 10
        eligible = sorted({k % lanes, (k + r.randint(1, 3)) % lanes})
        jobs.append([i, r.randint(14, 36), risk, common, eligible, r.randint(6, 9)])
        outside[0].append(r.choice([0, 1, 1, 2]))
        outside[1].append(
            r.choice([0, 0, 1, 2, 4] if case != "scarce" else [2, 3, 4, 5])
        )
        failure = r.randrange(100) < risk
        hazard[i] = [
            failure,
            r.randrange(100) < (common if failure else 8),
            case == "uncertain" and k == 0,
        ]
    return jobs, outside, hazard


def score(
    jobs, outside, terms, completion, unresolved, duration, planning, cpu, cut, waiting
):
    # All money in the contract is a transfer. Charge displacement once to the
    # owner whose calendar the agreement blocked. No residual scrap credit.
    value = {x[0]: x[1] for x in jobs}
    on = [i for i, delay in completion.items() if delay <= DEADLINE]
    elapsed = [completion.get(i, duration) for i in value]
    benefit = sum(value[i] for i in on)
    displacement = sum(outside[1][t[0] % 10] for t in terms if t[9])
    primary = sum(outside[0][t[0] % 10] for t in terms)
    material = 2 * len(cut)
    scrap = 2 * (len(cut) - len(completion))
    operations = 0.08 * duration + 0.02 * cpu + 0.01 * planning + 0.015 * waiting
    penalty = 4 * (10 - len(on)) + 0.08 * sum(elapsed)
    total = benefit - material - scrap - displacement - primary - operations - penalty
    return dict(
        on_time=len(on),
        accepted=len(completion),
        unresolved=len(unresolved),
        sheets=len(cut),
        scrap=len(cut) - len(completion),
        displacement=displacement,
        opportunity=primary,
        option_count=sum(t[9] > 0 for t in terms),
        value=total,
        benefit=benefit,
        overhead=operations,
        duration=duration,
        cpu=cpu,
        wait=waiting,
        late_cost=penalty,
        latency=list(completion.values()),
        planning=planning,
    )


def cpu_used():
    return sum(
        x.ru_utime + x.ru_stime
        for x in (
            resource.getrusage(resource.RUSAGE_SELF),
            resource.getrusage(resource.RUSAGE_CHILDREN),
        )
    )


def trial(kind, arm, world, case="regime"):
    c = Cell(f"{case}-{world}-{kind}-{arm}", kind)
    frames = []
    planner = "planner"
    try:
        c.setup("live")
        for window in range(3):
            jobs, outside, hazard = arrivals(case, world, window)
            start = mono()
            cpu = cpu_used()
            tick = c.b["tick"]
            before = c.b["cash"]
            base = len(c.timings)
            history = c.call("owner0", "demand", tick, jobs, arm)
            bids = [
                c.call("owner" + str(i + 1), "offer", tick, jobs, outside[i], arm)
                for i in range(2)
            ]
            offers = [x[0][3] for x in bids]
            sent = mono()
            proposal = c.call(planner, "plan", tick, jobs, offers, history, arm)
            planning = (mono() - sent) / 1000
            assert planning <= 2, "planning budget exceeded"
            for i in range(3):
                c.call("owner" + str(i), "approve", tick, proposal, bids)
            terms = proposal["terms"]
            assert terms
            c.tx("reserve", terms)
            locked = mono()
            peak = c.b["escrow"]
            exposure = c.b["cash"]
            time.sleep(0.01)
            c.tx("cut", terms)
            loss_start = mono()
            if case in ("planner", "regime") and window == 1:
                pending = c.replace({"rev": 1})
                planner = "replacement"
                assert {p[0] for p in pending if p[1] == "primary"} == {
                    t[0] for t in terms
                }
            interrupted = [t for t in terms if hazard[t[0]][2]]
            ok = [t for t in terms if not hazard[t[0]][0] and t not in interrupted]
            absent = [t for t in terms if t not in ok + interrupted]
            if interrupted:
                c.tx("unknown_B", interrupted)
            used = {}
            recovery = []
            payout = [0, 0, 0]

            def complete(rows, letter):
                if not rows:
                    return
                time.sleep(0.01)
                c.tx("finish_" + letter, rows)
                c.tx("apply", rows)
                for t in rows:
                    used[t[0]] = (mono() - start) / 1000
                    if letter == "C":
                        recovery.append((mono() - loss_start) / 1000)
                payout[1 if letter == "B" else 2] += sum(
                    t[6 if letter == "B" else 9] for t in rows
                )

            complete(ok, "B")
            for _ in range(3):
                c.tx("tick")
            if absent:
                c.tx("handoff", absent)
            can = [t for t in absent if t[9] and not hazard[t[0]][1]]
            lost = [t for t in absent if t[9] and hazard[t[0]][1]]
            complete(can, "C")
            for _ in range(2):
                c.tx("tick")
            if lost:
                c.tx("expire_cut", lost)
            end = mono()
            duration = (end - start) / 1000
            for i in range(3):
                c.call("owner" + str(i), "learn", tick)
            metric = score(
                jobs,
                outside,
                terms,
                used,
                interrupted,
                duration,
                planning,
                cpu_used() - cpu,
                terms,
                (end - locked) / 1000,
            )
            premiums = sum(t[8] for t in terms)
            fees = [-premiums - sum(payout), payout[1], payout[2] + premiums]
            net = [
                metric["value"]
                + metric["opportunity"]
                + metric["displacement"]
                + fees[0],
                fees[1] - metric["opportunity"],
                fees[2] - metric["displacement"],
            ]
            assert math.isclose(sum(net), metric["value"], abs_tol=1e-7)
            frame = dict(
                window=window,
                kind=kind,
                world=world,
                policy=arm,
                case=case,
                arrivals=jobs,
                offers=offers,
                history=history,
                proposal=proposal,
                known_bytes=len(
                    json.dumps([tick, jobs, offers, history, arm]).encode()
                ),
                assessment=metric,
                recovery=recovery,
                stages=c.timings[base:],
                premium=premiums,
                locked=peak,
                deposit=sum(t[7] for t in terms),
                balances=[before, exposure, c.b["cash"]],
                net=net,
                completion=used,
                realized=hazard,
            )
            frames.append(frame)
            put(c.out / "windows.json", frames)
        c.finish()
        assert all(x["applied"] for x in c.b["jobs"] if x["paid"])
        return c.out
    finally:
        c.close()


if __name__ == "__main__":
    trial(*sys.argv[1:])
