"""Reify an outstanding decision at a 4/3 validator cut and require the same proof after healing."""

from runtime import *
from uncertainty import refused
from allocation import candidate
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
                refused(lambda: c.record("finish_B", x))
            if group == 7:
                c.until(lambda: c.synced(2) or c.synced(3), 140)
                c.settle(packet)
                refused(lambda: c.call("plant", "consent", cmd, 2, None))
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
    for x in [
        None,
        {},
        [],
        float("nan"),
        {"discount": 25, "epsilon": True},
        {"discount": 25, "epsilon": 10, "vote": 1},
        {"epsilon": -1, "discount": 100},
    ]:
        assert candidate(x) == "rule"
    folders = load(R / "native-forks.json")
    checked = []
    for case, name in folders.items():
        folder = R / name
        data = load(folder / "proof.json")
        assert audit(folder) == data[0]["terminal"]
        for change in [
            "delete",
            "rebalance",
            "duplicate",
            "rewrite",
            "replace_witness",
            "wrong_deployment",
        ]:
            shadow = deepcopy(data)
            stream = shadow[0]["events"]
            if change == "delete":
                stream.pop(2)
            if change == "rebalance":
                for cash in (
                    stream[-1]["book"]["cash"],
                    stream[-1]["cash"],
                    shadow[0]["terminal"]["cash"],
                ):
                    cash[0] += 1
                    cash[2] -= 1
            if change == "duplicate":
                stream.insert(2, stream[2])
            if change == "rewrite":
                stream[1]["packet"][0][5][0][3] += 1
            if change in ("replace_witness", "wrong_deployment"):
                idx = next(
                    k for k, x in enumerate(stream) if x["packet"][0][4] == "finish_B"
                )
                p = stream[idx]["packet"]
                if change == "replace_witness":
                    p[1][-1] = p[1][-2]
                else:
                    p[0][0] = "ab" * 32
                scratch = V / "private" / "negative"
                scratch.mkdir(exist_ok=True)
                put(
                    scratch / "check.json",
                    [stream[idx - 1]["book"], p, stream[idx]["time_us"]],
                )
                bad = sp.run(
                    sandbox(L / "offline.sb", EXE, "check", scratch),
                    capture_output=True,
                )
                assert bad.returncode and b"Error:" in bad.stderr
            try:
                audit(folder, shadow)
            except Exception:
                checked.append([case, change])
            else:
                raise AssertionError(change)
    put(R / "negative.json", checked)
    print(
        "Rejected",
        len(checked),
        "altered histories, 16 native packets and 7 invalid policy proposals",
    )


if __name__ == "__main__":
    {"partition": partition, "mutations": mutations}[sys.argv[1]]()
