"""Single isolated matched-workload cell. Invoked by matched.py in a fresh interpreter."""

from pathlib import Path
import hashlib, json, os, sys, time, resource

if not __debug__:
    raise RuntimeError("validation requires assertions")
HERE = Path(__file__).resolve().parent
WIDTH = (7, 5, 7, 5)


def price(seconds, gas, capital, signatures):
    return 0.025 * seconds + 0.0001 * gas + 0.0005 * capital + 0.001 * signatures


def persist(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, sort_keys=True, indent=2))
    temp.replace(path)


def check(profile, b, folder, kind):
    import network as n

    assert len(b["jobs"]) == 4 and not b["escrow"] and sum(b["cash"]) == 300
    previous = profile == "v8"
    assert b["phase"] == ("DISSOLVED" if previous else "OPEN")
    assert b["cash"][0] == (140 if previous else 70)
    receipts = n.load(folder / "receipts.json")
    assert set(receipts) == set("0123")
    geometry = []
    for i, (w, job) in enumerate(zip(WIDTH, b["jobs"], strict=True)):
        assert job["phase"] == "paid" and job["terms"][0] == i
        receipt = receipts[str(i)]
        artifact = receipt["artifact"]
        assert artifact.get("sheets", artifact.get("plan", {}).get("sheets")) == 1
        if previous:
            assert job["terms"] == [i, 10, 6, 2]
            demand = receipt["request"]
            assert demand["parts"] == [[w, 10]] and demand["stock"] == [12, 10]
            assert demand["deadline"] == 26 and not demand["rotation"]
            assert artifact["plan"]["placements"] == [[0, 0, 0, 0, w, 10]]
            assert artifact["manifest"] == [[0, 10 * w, 120 - 10 * w]]
            assert (
                receipt["consumption"]["accepted"]
                and receipt["consumption"]["assembled"] == 1
            )
            done = artifact["makespan"]
        else:
            assert job["terms"] == [i, 0, w, 10, 0, 26, 0, 10, i + 1, 0]
            assert artifact["placements"] == [[i, 0, 0, 0, 0, w, 10]]
            assert artifact["remnants"] == [[0, w, 0, 12 - w, 10]]
            done = artifact["operations"][0][-1]
        assert done <= 26
        geometry.append([i, w, 10, 120 - w * 10, 10, 26])
    proof = n.load(folder / "proof.json")
    assert len(proof) == (8 if kind == "native" else 1)
    events = proof[0]["events"]
    timeline = n.load(folder / "times.json")
    lock = 0
    for i, (entry, observation) in enumerate(zip(events, timeline, strict=True)):
        assert entry["revision"] == observation["revision"] == i + 1
        assert entry["packet"][0][4] == observation["stage"]
        assert len(entry["packet"][1]) == observation["signatures"]
        assert entry["escrow"] == observation["escrow"]
        assert observation["approval_ms"] >= 0
        if i:
            a = timeline[i - 1]
            dt = observation["end"] - a["end"]
            assert dt >= 0
            lock += a["escrow"] * dt / 1000
    return dict(
        geometry=geometry,
        outputs=4,
        balances=b["cash"],
        revisions=len(events),
        proof_sha256=hashlib.sha256((folder / "proof.json").read_bytes()).hexdigest(),
        gas=sum(e.get("gas", 0) for e in events),
        signatures=sum(len(e["packet"][1]) for e in events),
        approval_ms=sum(x["approval_ms"] for x in timeline),
        capital=lock,
        capital_per=lock / 4,
    )


def execute(c, profile):
    import network as n
    from network import mono

    begin = c.started
    c.setup()
    boot = mono()
    if profile == "v8":
        c.form()
        assert c.preferred == 2
    else:
        from economy import order, serve
    admitted = mono()
    latencies = []
    for i, w in enumerate(WIDTH):
        start = mono()
        if profile == "v8":
            terms = [i, 10, 6, c.preferred]
            vote = c.call("planner", "budget", terms)
            assert vote["action"] == "authorize"
            c.log("budget", proposal=vote)
            c.tx("authorize", [terms])
            c.tx("complete", [terms], c.make(terms))
        else:
            contract = order(i, partner=True, local=14, value=18)
            contract["rows"] = [[i, 0, w, 10, 0, 26, 0]]
            assert serve(c, contract) == "exchange"
        latencies.append((mono() - start) / 1000)
    complete = mono()
    if profile == "v8":
        assert not c.vote(0)
        c.tx("wind")
        c.tx("close")
    closed = mono()
    c.finish()
    data = check(profile, c.b, c.out, c.kind)
    end = mono()
    elapsed = (end - begin) / 1000
    assert abs(sum(latencies) - (complete - admitted) / 1000) < 0.1
    data.update(
        full_seconds=elapsed,
        setup=(boot - begin) / 1000,
        admission=(admitted - boot) / 1000,
        production_seconds=(complete - admitted) / 1000,
        closure=(closed - complete) / 1000,
        verification=(end - closed) / 1000,
        latencies=latencies,
        cost=price(elapsed, data["gas"], data["capital"], data["signatures"]),
    )
    return data


def worker(mode, profile, kind, target, adapter):
    assert (
        mode in ("execute", "verify")
        and profile in ("v8", "v9")
        and kind in ("native", "direct")
    )
    if profile == "v8":
        sys.path.insert(0, adapter)
        sys.path.append(str(HERE.parent / "factory"))
    import network as n

    assert n.HERE == (Path(adapter) if profile == "v8" else HERE)
    f = Path(target)
    row = n.load(f)
    assert row["profile"] == profile and row["kind"] == kind
    if mode == "verify":
        folder = n.R / row["folder"]
        assert folder.resolve().parent == n.R.resolve()
        if folder.is_symlink():
            raise ValueError("invalid folder")
        b = n.inspect(folder)
        data = check(profile, b, folder, kind)
        assert all(row[k] == v for k, v in data.items())
        assert row["cost"] == price(
            row["full_seconds"], data["gas"], data["capital"], data["signatures"]
        )
        assert len(row["latencies"]) == 4 and min(row["latencies"]) > 0
        assert abs(sum(row["latencies"]) - row["production_seconds"]) < 0.1
        assert (
            abs(
                row["full_seconds"]
                - sum(
                    row[k]
                    for k in (
                        "setup",
                        "admission",
                        "production_seconds",
                        "closure",
                        "verification",
                    )
                )
            )
            < 1e-6
        )
        return
    assert row["state"] == "started" and "folder" not in row
    started = time.monotonic()
    c = n.Cell("matched", kind)
    try:
        row.update(folder=c.name, start_load=os.getloadavg()[0])
        persist(f, row)
        row.update(execute(c, profile))
    finally:
        c.close()
    cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
    row.update(
        state="completed",
        end_load=os.getloadavg()[0],
        child_cpu_s=cpu.ru_stime + cpu.ru_utime,
        child_peak_bytes=cpu.ru_maxrss,
        driver_cpu_s=time.process_time(),
        wall_seconds=time.monotonic() - started,
    )
    persist(f, row)


if __name__ == "__main__":
    worker(*sys.argv[1:])
