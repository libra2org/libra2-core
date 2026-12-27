"""Fault injection lives outside every signer and outside the study."""

from runtime import *
from experiment import term
from check import mutations


def require_denial(c, label, action):
    try:
        action()
    except ValueError as exc:
        expected = {
            "old generation fenced": "wrong finisher",
            "another buyer cannot buy the same slot": "exclusive calendar conflict",
            "wrong stock owner": "invalid owner or stock generation",
            "consumer receipt already used": "unavailable or consumed",
            "no non-execution evidence after lost acknowledgement": "completion or custody conflict",
            "unknown primary blocks backup": "wrong finisher",
            "prior generation cannot sign": "stale proof",
            "revoked provider refused": "revoked seat",
        }
        assert expected[label] in str(exc), str(exc)
        c.log("rejected", reason=label, detail=str(exc)[:180])
        return
    raise AssertionError("unexpected acceptance " + label)


def handoff(c):
    c.setup("live")
    demand = [[0, 32, 60, 5, [0, 1], 8]]
    h = c.call("owner0", "demand", 0, demand, "learn")
    bids = [c.call("owner" + str(i), "offer", 0, demand, [0], "learn") for i in [1, 2]]
    plan = c.call("planner", "plan", 0, demand, [b[0][3] for b in bids], h, "learn")
    assert plan["terms"][0][9] > 0
    for i in range(3):
        c.call("owner" + str(i), "approve", 0, plan, bids)
    put(c.out / "decision.json", dict(problem=demand, bids=bids, plan=plan))
    t = plan["terms"]
    c.tx("reserve", t)
    stale = c.b
    c.tx("cut", t)
    c.kill("planner")
    c.kill("owner1")
    # Drop the scheduler cache and every proposed term. The transport still
    # knows process handles and the pinned deployment, not a settlement plan.
    del plan, t
    c.b = None
    c.worker("replacement")
    c.b = c.call("replacement", "observe")
    assert c.b["rev"] > stale["rev"]
    revision, open_jobs = c.call("replacement", "recover", stale)
    assert revision == c.b["rev"] and open_jobs == [[0, "primary", 3]]
    c.log("reconstructed", revision=revision, obligations=open_jobs, stale_ignored=True)
    t = [j["terms"] for j in c.b["jobs"] if j["terms"][0] == open_jobs[0][0]]
    assert len(t) == 1
    for _ in range(9):
        revision, remaining = c.call("replacement", "recover", None)
        if not remaining:
            break
        # Cross a second, read-only boundary with just the open obligations.
        msg = [revision, c.b["tick"], remaining]
        run = sp.run(
            sandbox(c.d / "replacement.sb", PY, "-B", HERE / "responder.py"),
            input=json.dumps(msg),
            text=True,
            capture_output=True,
            check=True,
            timeout=10,
        )
        rev, advice = json.loads(run.stdout)
        assert rev == c.b["rev"] and len(advice) == 1
        idx, op = advice[0]
        assert idx == 0
        c.log("advice", revision=rev, op=op)
        c.tx(op, [] if op == "tick" else t, payer=2)
    assert c.b["jobs"][0]["applied"] and c.b["jobs"][0]["paid"] == 2
    c.worker("owner1")
    require_denial(c, "old generation fenced", lambda: c.sign("finish_B", t))
    c.replace(stale)
    assert not c.call("replacement", "recover", None)[1]
    c.finish()
    assert mutations(c.out) == 10


def parallel(c):
    c.setup()
    x = term()
    y = term(1, 1)
    y[1] = 2
    y[2] = 31
    y[8:] = [0, 0]
    z = term(2, 0)
    other = term(3, 2)
    c.tx("reserve", [x])
    require_denial(
        c, "another buyer cannot buy the same slot", lambda: c.sign("reserve", [z])
    )
    fake = term(4, 4)
    fake[1] = 1
    require_denial(c, "wrong stock owner", lambda: c.sign("reserve", [fake]))
    c.tx("reserve", [y], payer=2)
    c.tx("reserve", [other])
    # Finish one while another is held and a third has uncertain custody.
    c.tx("cut", [x, y, other])
    cmd, sigs = c.sign("finish_B", [x])  # Lost reply after the physical journal commit
    c.kill("plant")
    c.worker("plant")
    c.tx("unknown_B", [x])
    c.tx("unknown_B", [other])
    c.tx("finish_B", [y])
    c.kill("planner")
    assert c.replace()[1][1] == "accepted"
    c.tx("apply", [y], payer=2)
    require_denial(c, "consumer receipt already used", lambda: c.sign("apply", [y]))
    assert c.b["escrow"] == 36
    for _ in range(3):
        c.tx("tick")
    require_denial(
        c,
        "no non-execution evidence after lost acknowledgement",
        lambda: c.sign("handoff", [x]),
    )
    c.tx("confirm_B", [x])
    c.tx("apply", [x])
    # No permission to finish or release the other job until the plant responds.
    assert c.b["escrow"] == 18 and c.b["jobs"][2]["phase"] == "unknown_B"
    require_denial(
        c, "unknown primary blocks backup", lambda: c.sign("finish_C", [other])
    )
    c.finish()


def lifecycle(c):
    c.setup()
    x = [term()]
    c.tx("reserve", x)
    stale = [c.net, now() + 70000000, c.b["generation"], 0, "cut", x, ""]
    new_key = c.call("owner1", "new")
    c.tx("rotate", extra="1/" + new_key)
    require_denial(
        c,
        "prior generation cannot sign",
        lambda: c.call("plant", "consent", stale, c.b["rev"], None),
    )
    c.tx("cut", x)
    c.tx("revoke", extra="1/")
    require_denial(c, "revoked provider refused", lambda: c.sign("finish_B", x))
    for _ in range(3):
        c.tx("tick")
    c.tx("handoff", x, payer=2)
    c.tx("finish_C", x, payer=2)
    c.tx("apply", x, payer=2)
    c.finish()


def split(c):
    c.setup()
    x = [term()]
    for group in (5, 4, 7):
        for i in range(7):
            c.kill("v" + str(i))
        c.nodes(split=group)
        if group == 5:
            c.until(lambda: c.synced(1, range(5)))
            c.tx("reserve", x)
            c.until(lambda: c.synced(2, range(5)))
        elif group == 4:
            c.until(lambda: c.synced(2, range(4)))
            cmd, sigs = c.sign("cut", x)
            packet = [cmd, sigs, 0]
            c.submit(packet)
            time.sleep(6)
            assert c.synced(2, range(4))
        else:
            c.until(lambda: c.synced(2) or c.synced(3), 140)
            c.settle(packet)
            c.tx("finish_B", x)
            c.tx("apply", x)
            c.until(lambda: c.synced(5))
        c.log("partition", majority=group, revision=c.b["rev"])
    c.finish()


def quorum(c):
    c.setup()
    x = [term()]
    c.kill("replica1")
    c.tx("reserve", x)
    c.tx("cut", x)
    c.replace()
    c.worker("replica1")
    for e in c.history:
        c.call("replica1", "commit", e["packet"], e["time_us"], e["book"])
    c.kill("replica0")
    c.tx("finish_B", x)
    c.tx("apply", x)
    c.finish()


def run(name):
    c = Cell(name, "replicated" if name == "quorum" else "native")
    try:
        dict(
            handoff=handoff,
            parallel=parallel,
            lifecycle=lifecycle,
            split=split,
            quorum=quorum,
        )[name](c)
    finally:
        c.close()


if __name__ == "__main__":
    for name in sys.argv[1:]:
        run(name)
