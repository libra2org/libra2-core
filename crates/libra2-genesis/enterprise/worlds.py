"""Scenario drivers inject demand and faults. The driver never reads principal keys."""

import sys, time
from network import verify, replay, now
from experiment import run, refuse


def operating(c, ending, offset=0):
    c.form()
    for i in range(offset, offset + 2):
        t = [i, 12, 6, c.preferred]
        financial = c.call("planner", "budget", t)
        assert financial["action"] == "authorize"
        c.log("budget", proposal=financial)
        c.tx("authorize", [t])
        c.tx("complete", [t], c.make(t))
    if ending == "adverse":
        for i in (offset + 2, offset + 3):
            # Previously guaranteed customer price, with a realized production cost shock.
            t = [i, 10, 10, 2]
            rolling = sum(a for rev, a in c.b["spend"] if rev > c.b["rev"] - 7)
            if rolling + t[2] + 3 > 39:
                refuse(c, "rolling budget", lambda: c.sign("authorize", [t]))
                break
            c.tx("authorize", [t])
            c.tx("complete", [t], c.make(t))
        assert not c.vote(4, 10, 10)
        c.tx("wind")
        c.tx("close")
        return
    i = offset + 2
    t = [i, 12, 6, 2]
    old = c.tx("reserve", [t])
    if ending in ("suspended", "residual"):
        c.tx("start", [t])
    inherited = c.replace()
    assert len(inherited) == 1 and inherited[0]["terms"] == t
    if inherited[0]["permit"]:
        c.tx("uncertain", [t])
        refuse(c, "no duplicate execution", lambda: c.sign("transfer", [t]))
        refuse(c, "no new business", lambda: c.sign("reserve", [[i + 1, 12, 6, 3]]))
        if ending == "suspended":
            return
        c.tx("wind")
        refuse(c, "claims before distributions", lambda: c.sign("close"))
        c.rejoin("owner2")
        refuse(c, "late stale signature", lambda: c.call("owner2", "consent", old[0]))
        c.tx("deliver", [t], c.make(t))
        c.tx("settle", [t])
    else:
        ad, sig = c.call("owner3", "advertise")
        verify(c.b["keys"][10], "ad", [c.net, ad], sig)
        assert ad["service"] == "layout" and ad["capacity"]
        c.log("replacement discovered", advertisement=ad, signature=sig)
        c.tx("transfer", [t])
        u = c.b["jobs"][-1]["terms"]
        c.tx("start", [u])
        c.tx("deliver", [u], c.make(u, True))
        c.tx("resume")
        proposal = [i + 1, 18, 10, 2]
        req = c.call("replacement", "budget", proposal)
        assert (
            req["action"] == "defer"
            and req["cost"] < req["benefit"]
            and req["available"] < req["cost"] + req["reserve"]
        )
        c.log("liquidity", proposal=req, terms=proposal, unavailable=c.b["escrow"])
        refuse(c, "reserve floor", lambda: c.sign("reserve", [proposal]))
        c.tx("settle", [u])
        c.rejoin("owner2")
        c.rejoin("owner4")
        for role in ["owner2", "owner4"]:
            refuse(c, "stale authorization", lambda: c.call(role, "consent", old[0]))
        if c.vote(6 if ending == "renew" else 0):
            c.tx("renew")
            assert c.b["expiry"] == 64
            v = [i + 1, 12, 6, 3]
            c.tx("authorize", [v])
            c.tx("complete", [v], c.make(v))
            return
        c.tx("wind")
    closing = c.sign("close")
    c.submit(closing)
    c.kill("owner1")
    c.rejoin("owner1")
    if c.native:
        c.settle(closing)
    c.log(
        "distribution recovered", revision=c.b["rev"], distribution=c.b["distribution"]
    )
    refuse(c, "duplicate distribution", lambda: replay(c.b, closing, now(), c.net))
    refuse(c, "reopen", lambda: c.sign("resume"))
    refuse(c, "late claim", lambda: c.sign("settle", [t]))


def partition(c):
    assert c.native and c.b["rev"] == 2
    for group in (5, 4, 7):
        for i in range(7):
            c.kill("v" + str(i))
        c.nodes(split=group)
        if group == 5:
            c.until(lambda: c.synced(2, range(5)))
            assert c.vote(4)
            c.tx("ratify")
            c.until(lambda: c.synced(3, range(5)))
        if group == 4:
            c.until(lambda: c.synced(3, range(4)))
            packet = c.sign("admit")
            c.submit(packet)
            time.sleep(7)
            assert c.synced(3, range(4))
        if group == 7:
            c.until(lambda: c.synced(3) or c.synced(4), 140)
            c.settle(packet)
            c.tx("activate")
            c.until(lambda: c.synced(5))
        c.log("partition", group=group, revision=c.b["rev"])


def main(label, kind="native"):
    if label == "split":
        return run(label, kind, partition)
    assert label in ("dissolve", "renew", "residual", "suspended", "adverse")
    return run(label, kind, lambda c: operating(c, label))


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        main(*arg.split("/"))
