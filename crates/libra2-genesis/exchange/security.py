"""Reify an outstanding decision at a 4/3 validator cut and require the same proof after healing."""

from runtime import *
from trials import denied
from copy import deepcopy


def partition():
    c = Cell("split")
    try:
        c.setup()
        x = [[0, 0, 0, 0, 0, 0, 12, 6, 1, 9]]
        for group in (5, 4, 7):
            for i in range(7):
                c.kill("v" + str(i))
            c.nodes(split=group)
            if group == 5:
                c.until(lambda: c.synced(1, range(5)))
                c.tx("reserve", x)
                c.until(lambda: c.synced(2, range(5)))
            if group == 4:
                c.until(lambda: c.synced(2, range(4)))
                cmd, proof = c.sign("cut", x)
                packet = [cmd, proof, 0]
                c.submit(packet)
                time.sleep(6)
                assert c.synced(2, range(4))
                denied(c, "four cannot authorize", lambda: c.record("finish_B", x))
            if group == 7:
                c.until(lambda: c.synced(2) or c.synced(3), 140)
                c.settle(packet)
                denied(
                    c, "stale permit", lambda: c.call("plant", "consent", cmd, 2, None)
                )
                c.queue("admit deliver start effect complete observe", x)
                c.record("finish_B", x)
                c.kill("plant")
                c.rejoin("plant")
                c.tx("finish_B", x)
                c.tx("apply", x)
                c.until(lambda: c.synced(5))
            c.log("partition", group=group, revision=c.b["rev"])
        c.finish()
        put(R / "partition.json", c.out.name)
    finally:
        c.close()


def mutations():
    tests = []
    for case in ["success", "uncertain", "exchange", "delayed"]:
        folder = R / load(R / ("native-" + case + ".json"))["folder"]
        data = load(folder / "proof.json")
        audit(folder)
        for change in (
            "prune",
            "reorder",
            "consent",
            "foreign",
            "extend",
            "replay",
            "double",
            "balance",
            "corrupt",
            "quorum",
        ):
            shadow = deepcopy(data)
            events = shadow[0]["events"]
            idx = next(
                i
                for i, e in enumerate(events)
                if e["packet"][0][4].startswith("finish_")
            )
            pkt = events[idx]["packet"]
            if change == "prune":
                events.pop(2)
            if change == "reorder":
                events[1:3] = events[2:0:-1]
            if change == "consent":
                pkt[1].pop(0)
            if change == "foreign":
                pkt[0][0] = "ff" * 32
            if change == "extend":
                pkt[0][1] += 120000001
            if change == "replay":
                pkt[0][7] -= 1
            if change == "double":
                events.insert(idx, events[idx])
            if change == "balance":
                events[-1]["book"]["cash"][0] += 1
            if change == "corrupt":
                pkt[1][-1] = pkt[1][-2]
            if change == "quorum":
                shadow[2]["threshold"] = 40
            if change in ("consent", "foreign", "extend", "replay", "corrupt"):
                d = V / "private" / ("test-" + str(time.time_ns()))
                d.mkdir()
                put(
                    d / "check.json",
                    [events[idx - 1]["book"], pkt, events[idx]["time_us"]],
                )
                outcome = sp.run(
                    sandbox(L / "offline.sb", EXE, "check", d), capture_output=True
                )
                assert outcome.returncode and b"Error:" in outcome.stderr
            try:
                audit(folder, shadow)
            except Exception as e:
                tests.append([case, change, type(e).__name__])
            else:
                raise AssertionError(change)
    assert len(tests) == 40
    if (R / "negative.json").exists():
        assert tests == load(R / "negative.json")
    else:
        put(R / "negative.json", tests)
    print("PASS 40 replay mutations including 20 native packet rejections")


if __name__ == "__main__":
    if sys.argv[1] == "partition":
        if not (R / "partition.json").exists():
            partition()
        else:
            inspect(R / load(R / "partition.json"))
    else:
        mutations()
