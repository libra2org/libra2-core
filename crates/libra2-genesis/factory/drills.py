from lab import *
from verify import reconcile


def observe(a):
    d = a.d / "observer"
    d.mkdir(exist_ok=True)
    put(d / "endpoint", a.apis[0])
    policy = d / "rule.sb"
    policy.write_text(
        f'(version 1)\n(allow default)\n(deny network*)\n(allow network* (local ip "localhost:*") (remote ip "localhost:{a.apis[0].split(":")[-1]}"))\n(deny file-read-data file-write* (subpath "/Users"))\n(allow file-read-data (subpath "{F}") (subpath "{ROOT}/libra2-python-sdk/.venv"))\n(allow file-read-data file-write* (subpath "{d}"))'
    )
    assert (
        sp.run(
            sandbox(policy, "/bin/cat", a.roles[0] / "keys"),
            stderr=sp.DEVNULL,
            stdout=sp.DEVNULL,
        ).returncode
        != 0
    )
    a.spawn("coordinator", policy, [os.environ["PY"], "-B", F / "observer.py", d], d)
    a.until(lambda: (d / "latest").exists())


def scaled(scale):
    return [
        10 * scale,
        10 * scale,
        [[i, w * scale, h * scale, 0, 0] for i, w, h, _, _ in FIXTURE[2]],
    ]


def demo():
    a = Lab("demo")
    try:
        a.setup("guarded.py", extra={1: {"earn_first": True}})
        observe(a)
        a.kill("coordinator")
        a.until(lambda: all((a.mail / f"ad-{i}").exists() for i in [1, 2]))
        put(a.roles[2] / "load", 4)
        (a.roles[0] / "crash-before-inventory").touch()
        a.demand(1, goal(0, scaled(2)))
        a.demand(0, goal(0, FIXTURE))
        a.until(lambda: bool(list(a.mail.glob("open-*"))))
        a.log("queue eased")
        put(a.roles[2] / "load", 0)
        a.until(lambda: a.children["agent0"].poll() == 71)
        a.log("post-settlement interruption")
        a.kill("agent0")
        a.role(0, "guarded.py")
        first = a.result(0, 0)
        next_order = a.result(1, 0)
        assert (
            first["provider"] == 1
            and first["paid"] >= next_order["paid"] > 0
            and next_order["provider"] == 2
        )
        assert first["sheets"] == next_order["sheets"] == 1
        a.demand(0, goal(1, scaled(3), 1))
        refusal = a.result(0, 1)
        assert refusal["action"] == "no budget" and not refusal["paid"]
        a.demand(0, goal(2, FIXTURE))
        assert a.result(0, 2)["action"] == "reuse"
        observe(a)
        a.until(lambda: int(read(a.d / "observer/latest")["rev"]) == 5)
        a.log("stale observer reconciled", revision=5)
        proof = a.finish()
        assert proof["events"][3]["book"]["income"] == next_order["paid"]
        print(reconcile(a.out, False))
    finally:
        a.close()


def head(addr):
    with urllib.request.urlopen("http://" + addr + "/v1", timeout=1) as f:
        return int(json.load(f)["ledger_version"])


def groups(a):
    # Simulate a returning reader carrying a higher authenticated high water mark.
    probe = a.d / "stale-reader"
    probe.mkdir()
    for f in ["pin.json", "deployment.json"]:
        shutil.copyfile(a.d / f, probe / f)
    put(probe / "revision.json", [3, [0] * 32])

    def denied():
        response = sp.run(
            sandbox(L / "loopback.sb", EXE, "watch", probe),
            capture_output=True,
            timeout=12,
        )
        return response.returncode and b"rollback" in response.stderr

    a.until(denied)
    a.log(
        "stale state rejected",
        escrow=health(a.apis[0])["escrow"],
        high_water=3,
        served=2,
    )

    for ids in [[0, 1], [2, 3], [4, 5], [6]]:
        for i in ids:
            a.kill("v" + str(i))
        alive = [j for j in range(7) if j not in ids]
        before = max(head(a.apis[j]) for j in alive)
        a.until(lambda: min(head(a.apis[j]) for j in alive) > before + 3)
        a.log(
            "whole group offline",
            seats=ids,
            prior=before,
            advanced=min(head(a.apis[j]) for j in alive),
            escrow=health(a.apis[alive[0]])["escrow"],
        )
        a.nodes(ids)
        a.until(lambda: a.synced(2) and min(head(a.apis[j]) for j in ids) > before)
        a.log("group rejoined", seats=ids)
    for i in range(7):
        a.kill("v" + str(i))
    a.nodes(split=5)
    a.until(lambda: a.synced(2))
    before = [head(x) for x in a.apis]
    a.until(lambda: min(head(x) for x in a.apis[:5]) > max(before) + 2)
    a.log("5/2 progress", versions=[head(x) for x in a.apis])
    for i in range(7):
        a.kill("v" + str(i))
    a.nodes(split=4)
    a.until(lambda: a.synced(2))
    time.sleep(3)
    versions = [head(x) for x in a.apis]
    a.role(2, "recovery.py")
    time.sleep(12)
    ends = [head(x) for x in a.apis]
    assert (
        max(versions) == max(ends)
        and a.synced(2)
        and all(int(health(addr)["escrow"]) > 0 for addr in a.apis)
    )
    a.log("4/3 halted", before=versions, after=ends, escrow=health(a.apis[0])["escrow"])
    for i in range(7):
        a.kill("v" + str(i))
    a.nodes()


def loss(topology=False):
    a = Lab("topology" if topology else "disappear")
    try:
        a.setup("recovery.py", {i: {"keeper": 2} for i in range(3)})
        observe(a)
        put(a.roles[2] / "load", 5)
        for i in (1, 2):
            (a.roles[i] / "offline-after-reserve").touch()
        (a.roles[0] / "stop-after-open").touch()
        a.demand(0, goal(0, FIXTURE, 9, 12500000))
        a.until(
            lambda: (a.roles[0] / "withdrawn").exists()
            and (a.roles[1] / "withdrawn").exists()
        )
        for name in ["agent0", "agent1", "coordinator"]:
            a.kill(name)
        a.until(lambda: a.synced(2))
        a.log("both silent", escrow=health(a.apis[0])["escrow"])
        if topology:
            a.kill("agent2")
            groups(a)
        a.until(lambda: a.synced(3))
        a.log("third-party refund", cash=health(a.apis[0])["cash"])
        a.kill("agent2")
        (a.mail / "ended-2").unlink(missing_ok=True)
        a.log("refund notification lost")
        (a.roles[2] / "offline-after-reserve").unlink()
        put(a.roles[2] / "load", 0)
        (a.roles[0] / "resume").touch()
        (a.roles[0] / "stop-after-open").unlink()
        a.role(2, "recovery.py")
        a.role(0, "recovery.py")
        row = a.result(0, 0)
        assert row["action"] == "refund"
        a.demand(0, goal(1, FIXTURE))
        replacement = a.result(0, 1)
        assert replacement["paid"] > 0 and replacement["provider"] == 2
        observe(a)
        a.until(lambda: int(read(a.d / "observer/latest")["rev"]) == 5)
        proof = a.finish()
        assert (
            proof["events"][2]["book"]["cash"] == [300, 0, 0]
            and proof["events"][2]["actor"] == 2
        )
        print(reconcile(a.out, False))
    finally:
        a.close()


def surprise(swap=False):
    a = Lab("permuted" if swap else "surprise", swap=swap)
    known = 2 if swap else 1
    late = 3 - known
    try:
        a.setup(extra={late: {"provide": False}})
        observe(a)
        a.kill("coordinator")
        a.until(lambda: (a.mail / f"ad-{known}").exists())
        a.demand(0, goal(0, FIXTURE))
        first = a.result(0, 0)
        assert first["provider"] == known and len(first["advertisements"]) == 1
        a.kill("agent" + str(late))
        file = a.roles[late] / "role.json"
        put(file, dict(read(file), provide=True))
        a.role(late)
        a.until(lambda: (a.mail / f"ad-{late}").exists())
        put(a.roles[known] / "load", 5)
        a.demand(0, goal(1, scaled(2)))
        second = a.result(0, 1)
        assert second["provider"] == late and len(second["offers"]) == 2
        put(a.roles[late] / "load", 3)
        fresh = scaled(3)
        fresh[0] = 33  # unobserved high-utilization family
        a.demand(0, goal(2, fresh, 2))
        last = a.result(0, 2)
        assert not last["paid"] and last["offers"]
        a.finish()
        print(reconcile(a.out, False))
    finally:
        a.close()


if __name__ == "__main__":
    {
        "demo": demo,
        "loss": loss,
        "topology": lambda: loss(True),
        "surprise": surprise,
        "permuted": lambda: surprise(True),
    }[sys.argv[1]]()
