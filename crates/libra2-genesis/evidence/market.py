"""Launch one fresh, keyed deployment. The harness injects failures only after finality."""

import resource
from runtime import *
from worlds import release, train


def cpu_used():
    return sum(
        t.ru_utime + t.ru_stime
        for t in [
            resource.getrusage(i)
            for i in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)
        ]
    )


def meters():
    cpu = cpu_used()
    # Loopback octets include any concurrent host traffic, a conservative proxy.
    network = int(
        sp.check_output(["/usr/sbin/netstat", "-ibn", "-I", "lo0"])
        .splitlines()[1]
        .split()[5]
    )
    return [mono(), cpu, network]


def trial(seed, case, arm, kind, optimization, nominee):
    world = release(seed, case)
    c = Cell("market", kind)
    c.parallel = bool(optimization & 1)
    name = "planner"
    frames = []
    measure = meters()
    try:
        c.setup("live")
        for w, frame in enumerate(world):
            tick = w * 5
            assert c.b["tick"] == tick
            before = c.b["cash"]
            base = len(c.timings)
            jobs = frame["jobs"]
            mode = nominee if arm == "adaptive" else arm
            start = mono()
            cpu0 = cpu_used()
            history = c.call("owner0", "demand", tick, jobs, mode)

            def offer(i):
                return c.call(
                    "owner" + str(i),
                    "offer",
                    tick,
                    jobs,
                    frame["cost"][i - 1],
                    frame["calendar"][i - 1],
                )

            gather = c.batch if c.parallel else lambda fn, seq: list(map(fn, seq))
            bids = gather(offer, frame["order"])
            proposed_at = mono()
            choice = c.call(
                name, "plan", tick, jobs, [b[0] for b in bids], history, mode, before
            )
            planned = mono()
            assert planned - proposed_at < 2000
            assert all(
                gather(
                    lambda i: c.call("owner" + str(i), "approve", tick, choice, bids),
                    range(4),
                )
            )
            approved = mono()
            terms = choice["terms"]
            assert terms
            c.tx("reserve", terms)
            c.tx("cut", terms)
            if w == 1:
                c.replace({"rev": 1})
                name = "replacement"

            def fate(t):
                return frame["hidden"][str(t[0])]

            if kind == "replicated" and w == 1:
                c.kill("replica1")
            gap = [t for t in terms if fate(t)[3]]
            primary = [t for t in terms if not fate(t)[0] and t not in gap]
            absent = [t for t in terms if t not in primary + gap]
            rescue = [t for t in absent if t[9] and not fate(t)[1 + t[4] // 16]]
            failed = [t for t in absent if t[9] and t not in rescue]
            observed = []

            def execute(stage, batch):
                if not batch:
                    return
                at = mono()
                c.record(stage, batch)
                observed.append([stage, at, mono()])
                c.tx(stage, batch)
                if stage.startswith("finish"):
                    c.tx("apply", batch)

            def advance(n):
                if optimization & 2:
                    c.tx("tick", extra=str(n))
                else:
                    for _ in range(n):
                        c.tx("tick")

            if gap:
                c.tx("unknown_B", gap)
            execute("finish_B", primary)
            advance(3)
            execute("handoff", absent)
            if kind == "replicated" and w == 1:
                c.worker("replica1")
            execute("finish_C", rescue)
            advance(2)
            execute("expire_cut", failed)
            end = mono()
            cpu1 = cpu_used()
            c.call("owner0", "learn")
            frames.append(
                dict(
                    tick=tick,
                    process_cpu=[cpu0, cpu1],
                    jobs=jobs,
                    history=history,
                    bids=bids,
                    proposal=choice,
                    begin=start,
                    proposed_at=proposed_at,
                    planned=planned,
                    approved=approved,
                    observed=observed,
                    stages=c.timings[base:],
                    end=end,
                    cash=c.b["cash"],
                )
            )
            put(c.out / "windows.json", frames)
        c.finish()
        done = meters()
        size = sum(
            f.stat().st_size
            for root in (c.d, c.out)
            for f in root.rglob("*")
            if f.is_file()
        )
        put(c.out / "resources.json", dict(begin=measure, end=done, storage=size))
        return c.out.name
    finally:
        c.close()


if __name__ == "__main__":
    k = sys.argv[1]
    if k == "train":
        put(R / "train.json", train())
    else:
        name = trial(
            "pilot-" + sys.argv[2],
            sys.argv[3],
            sys.argv[4],
            k,
            int(sys.argv[5]),
            load(R / "train.json")["nominee"],
        )
        print(name, flush=True)
