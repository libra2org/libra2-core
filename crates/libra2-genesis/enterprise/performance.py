"""Isolated single-cell randomized crossover. Each record includes cold launch and proof IO."""

from network import Cell, inspect, R, V, HERE, mono, put, load, audit
import os, random, resource, statistics, time, sys, math

sys.path.insert(0, str(HERE.parent / "exchange"))
import campaign

REG = R / "native-registry.json"
DATA = R / "trials"


def register():
    assert not REG.exists() and not DATA.exists()
    seed = os.urandom(16).hex()
    rng = random.Random(seed)
    tasks = []
    for i in range(6):
        block = [
            "legacy",
            "legacy_direct",
            "standing",
            "signed",
            "replicated",
            "unbundled",
        ]
        rng.shuffle(block)
        tasks.extend([[i, m] for m in block])
    put(
        REG,
        dict(
            seed=seed,
            created=time.time(),
            schedule=tasks,
            worlds=6,
            orders=4,
            scope="Paired operational feasibility only. One unavailable primary per four orders. Legacy batch uses historical simulated jobs. VIII verifies four genuine schedules and closes the treasury. Different scope precludes attributing the full difference to batching.",
            cost="0.025 elapsed seconds + 0.0001 gas + 0.0005 escrow unit seconds + 0.001 per economic signature. Increment vs matching signed direct. Formation and dissolution included.",
            methods="Empirical nearest-rank p95 and paired percentile bootstrap resampling 6 whole blocks, 4096 draws, 95%. Small samples are descriptive. One serial lab cell at a time on a shared Mac. One retry on transport failure before a signed outbox. Charge observed interruption.",
            targets=dict(approval=0.50, p95=0.40, incremental=0.35, capital=0.30),
        ),
    )
    DATA.mkdir()


def operate(c, i, split, lost):
    c.setup()
    begin = mono()
    c.form()
    startup = mono()
    latencies = []
    for n in range(4):
        start = mono()
        t = [4 * i + n, 12 + i % 3, 6, c.preferred]
        assert c.call("planner", "budget", t)["action"] == "authorize"
        if n == lost or split:
            c.tx("reserve", [t])
            if n == lost:
                c.kill("owner2")
                c.tx("transfer", [t])
                t = c.b["jobs"][-1]["terms"]
            c.tx("start", [t])
        else:
            c.tx("authorize", [t])
        digest = c.make(t)
        if split:
            c.tx("deliver", [t], digest)
            c.tx("settle", [t])
        else:
            c.tx("complete", [t], digest)
        if n == lost:
            c.tx("resume")
            c.rejoin("owner2")
        latencies.append((mono() - start) / 1000)
    assert not c.vote(0)
    c.tx("wind")
    c.tx("close")
    end = mono()
    c.finish()
    elapsed = (mono() - c.started) / 1000
    events = load(c.out / "proof.json")[0]["events"]
    gas = sum(e.get("gas", 0) for e in events)
    sigs = sum(len(e["packet"][1]) + len(e.get("replicas", {})) for e in events)
    capital = sum(
        t["escrow"] * (u["end"] - t["end"]) / 1000
        for t, u in zip(c.timings, c.timings[1:])
    )
    fees = 0.025 * elapsed + 0.0001 * gas + 0.0005 * capital + 0.001 * sigs
    assert (
        c.b["escrow"] == 0
        and len(c.b["jobs"]) == 4
        and all(j["phase"] == "paid" for j in c.b["jobs"])
    )
    return dict(
        world=i,
        kind=c.kind,
        folder=c.name,
        setup=(begin - c.started) / 1000,
        formation=(startup - begin) / 1000,
        first=latencies[0],
        steady=latencies[1:],
        seconds=(end - begin) / 1000,
        full_seconds=elapsed,
        verification=elapsed - (end - c.started) / 1000,
        orders=4,
        on=4,
        rescued=1,
        balances=c.b["cash"],
        operating=c.b["revenue"] - c.b["paid"],
        dependencies=c.b["rev"] - 2,
        gas=gas,
        signatures=sigs,
        capital=capital,
        capital_per=capital / 4,
        cost=fees,
        approval=sum(t["approval_ms"] for t in c.timings),
        load=os.getloadavg()[0],
    )


def attempts(block, arm):
    # A timeout after a signed outbox is ambiguous. Never resubmit it on resume.
    for i in range(2):
        f = DATA / f"{block}-{arm}.{i}.interruption"
        if not f.exists():
            return i
        prior = load(f)
        path = R / prior["folder"]
        assert path.parent == R and path.is_dir() and not path.is_symlink()
        if prior["signed"] or not prior.get("retryable", True):
            return None
    return None


def run():
    reg = load(REG)
    for i, arm in reg["schedule"]:
        dest = DATA / f"{i}-{arm}.json"
        if dest.exists():
            continue
        first_attempt = attempts(i, arm)
        if first_attempt is None:
            print("Retained failed trial", i, arm, flush=True)
            continue
        kind = {
            "legacy_direct": "direct",
            "signed": "direct",
            "replicated": "replicated",
        }.get(arm, "native")
        legacy = arm.startswith("legacy")
        lost = next(
            int(k)
            for k, v in campaign.world(reg["seed"], "speed", i)[2].items()
            if not v["B"]
        )
        assert not list((V / "active").iterdir()), "other lab cell running"
        for attempt in range(first_attempt, 2):
            print(time.ctime(), i, arm, attempt, flush=True)
            cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
            c = (campaign.Cell if legacy else Cell)("trial", kind)
            then = time.time()
            try:
                r = (
                    campaign.execute(c, reg["seed"], "speed", i, kind, "batch")
                    if legacy
                    else operate(c, i, arm == "unbundled", lost)
                )
            except Exception as err:
                c.close()
                logs = (
                    load(c.out / "events.json")
                    if (c.out / "events.json").exists()
                    else []
                )
                signed = any(e["event"] == "outbox" for e in logs) or any(
                    c.d.glob("*/signed-*.bcs")
                )
                retryable = isinstance(
                    err, (RuntimeError, TimeoutError, OSError, ValueError)
                )
                put(
                    DATA / f"{i}-{arm}.{attempt}.interruption",
                    dict(
                        folder=c.name,
                        error=repr(err)[:500],
                        seconds=time.time() - then,
                        signed=signed,
                        retryable=retryable,
                    ),
                )
                if not retryable:
                    raise
                if signed or attempt:
                    print("Trial failed", i, arm, repr(err)[:160], flush=True)
                    break
                continue
            finally:
                c.close()
            after = resource.getrusage(resource.RUSAGE_CHILDREN)
            r.update(
                arm=arm,
                lost=lost,
                cpu_s=after.ru_stime + after.ru_utime - cpu.ru_stime - cpu.ru_utime,
                child_peak_bytes=after.ru_maxrss,
                attempt=attempt,
            )
            for j in range(attempt):
                delay = load(DATA / f"{i}-{arm}.{j}.interruption")["seconds"]
                r["full_seconds"] += delay
                r["seconds"] += delay
                r["cost"] += 0.025 * delay
            put(dest, r)
            break
    analyze()


def analyze(deep=False):
    reg = load(REG)
    groups = {}
    missing = []
    for i, arm in reg["schedule"]:
        path = DATA / f"{i}-{arm}.json"
        if not path.exists():
            assert attempts(i, arm) is None, "trial has not finished"
            missing.append([i, arm])
            continue
        row = load(path)
        assert row["attempt"] == attempts(i, arm)
        assert row["arm"] == arm
        d = R / row["folder"]
        legacy = arm.startswith("legacy")
        if legacy:
            if deep:
                campaign.inspect(d)
            import check

            state = check.audit(d)
        else:
            state = inspect(d) if deep else audit(d)
        assert (
            row["balances"] == state["cash"]
            and row["world"] == i
            and row["on"] == 4
            and not state["escrow"]
        )
        ev = load(d / "proof.json")[0]["events"]
        sig = sum(len(e["packet"][1]) + len(e.get("replicas", {})) for e in ev)
        gas = sum(e.get("gas", 0) for e in ev)
        ts = load(d / "times.json")
        lock = sum(
            t["escrow"] * (u["end"] - t["end"]) / 1000 for t, u in zip(ts, ts[1:])
        )
        assert (
            sig == row["signatures"]
            and gas == row["gas"]
            and abs(
                row["cost"]
                - (
                    0.025 * row["full_seconds"]
                    + 0.0001 * gas
                    + 0.0005 * lock
                    + 0.001 * sig
                )
            )
            < 1e-6
        )
        groups.setdefault(arm, []).append(row)
    # Audit every finished deployment. Never impute a timed-out cell as a
    # completion. Only intact paired blocks contribute to exploratory ratios.
    excluded = {i for i, _ in missing}
    included = [i for i in range(reg["worlds"]) if i not in excluded]
    assert len(included) >= 2, "insufficient complete matched blocks"
    for arm, rows in groups.items():
        rows[:] = [r for r in rows if r["world"] not in excluded]
        assert [r["world"] for r in rows] == included
    for arm, rows in groups.items():
        for i, r in enumerate(rows):
            base = "legacy_direct" if arm.startswith("legacy") else "signed"
            r["incremental"] = r["cost"] - groups[base][i]["cost"]
            if base == "signed":
                assert r["balances"] == groups["standing"][i]["balances"]
    avg = statistics.mean

    def summary(rows, idx):
        out = {
            k: avg(rows[i][k] for i in idx)
            for k in "setup approval cost capital_per load incremental signatures dependencies cpu_s full_seconds".split()
        }
        out["p95"] = sorted(rows[i]["seconds"] for i in idx)[
            math.ceil(len(idx) * 0.95) - 1
        ]
        if "steady" in rows[0]:
            out["warm"] = avg(rows[i]["first"] for i in idx)
            out["steady"] = avg(avg(rows[i]["steady"]) for i in idx)
        return out

    n = range(len(included))
    table = {k: summary(rows, n) for k, rows in groups.items()}
    comparisons = {}
    rng = random.Random(reg["seed"])
    for base in ["legacy", "unbundled"]:
        out = {}
        for k, target in reg["targets"].items():

            def effect(idx):
                def measure(rows):
                    return (
                        max(rows[i]["seconds"] for i in idx)
                        if k == "p95"
                        else avg(rows[i][k] for i in idx)
                    )

                den = measure(groups[base])
                return 1 - measure(groups["standing"]) / den if den > 0 else None

            samples = [effect(rng.choices(n, k=len(n))) for _ in range(4096)]
            valid = sorted(v for v in samples if v != None)
            ci = [valid[102], valid[-103]] if len(valid) == 4096 else [None, None]
            out[k] = dict(reduction=effect(n), interval=ci, target=target)
        comparisons[base] = out
    data = dict(
        summary=table,
        comparisons=comparisons,
        blocks=len(n),
        ordered_trials=reg["schedule"],
        interruptions=[load(f) for f in sorted(DATA.glob("*.interruption"))],
    )
    if missing:
        data.update(
            failed_trials=missing,
            included_blocks=included,
            scheduled_blocks=reg["worlds"],
            scope="Incomplete campaign. Complete pairs only. No promotion.",
        )
    dst = R / "performance.json"
    if dst.exists():
        assert load(dst) == data
    else:
        put(dst, data)
    print(comparisons)


if __name__ == "__main__":
    {
        "register": register,
        "run": run,
        "verify": analyze,
        "deep": lambda: analyze(True),
    }[sys.argv[1]]()
