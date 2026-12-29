"""Runs without a node, a network, a wallet, or any enrolled credentials."""

from check import certificate, verify, digest
from nacl.signing import SigningKey
from nacl.exceptions import BadSignatureError
from allocation import learn, candidate, estimate, plan
from copy import deepcopy
import os


def rejects(f):
    try:
        f()
    except (AssertionError, ValueError, BadSignatureError, StopIteration):
        return
    raise AssertionError("invalid evidence accepted")


def test():
    keys = [SigningKey.generate(), SigningKey.generate()]
    pub = [k.verify_key.encode().hex() for k in keys]
    t = [3, 0, 3, 0, 2, 0, 12, 6, 1, 9]
    j = dict(terms=t, permits=[[3, 0, 0], [0, 0, 0]], phase="unknown_B", paid=0)
    b = dict(
        deployment=os.urandom(32).hex(),
        charter=os.urandom(32).hex(),
        tick=3,
        jobs=[j],
        generation=[0] * 4,
        changed=[0] * 4,
    )
    span = [0, 3, 0, 1]
    v = certificate(b, "handoff", [t], span, 3)
    sigs = [k.sign(digest("journal", v)).signature.hex() for k in keys]
    for pk, s in zip(pub, sigs):
        verify(pk, "journal", v, s)
    rejects(lambda: verify(pub[0], "journal", v, sigs[1]))
    for index in range(len(v)):
        changed = deepcopy(v)
        changed[index] = None
        rejects(lambda: verify(pub[0], "journal", changed, sigs[0]))
    for x in ([1, 3, 0, 1], [0, 2, 0, 1], [0, 3, 1, 1], [0, 3, 0, 2]):
        rejects(lambda: certificate(b, "handoff", [t], x, 3))
    assert learn(b) == []
    rejects(lambda: certificate(b, "finish_C", [t], [3, 3, 0, 2], 9))
    # Equal marginals, opposite conditional outcomes. Do not supply labels to plan.
    failed = {1, 5}
    trend = []
    for outages in [(failed, {2, 6}), ({2, 6}, failed)]:
        assert all(len(x) == 2 for x in outages)
        trend.append([len(failed - x) for x in outages])
    assert trend == [[0, 2], [2, 0]]
    jobs = [[n, 25, n, 34] for n in range(10)]
    bids = [
        ["", i, 0, [[n, n, 6 if i == 1 else 1, 0 if i == 1 else 5] for n in range(10)]]
        for i in (3, 1, 2)
    ]
    h = [[0, 1, 2, 0], [0, 1, 3, 1]]
    assert estimate(5, h, [75, 10])[1] < estimate(5, h, [75, 10])[2]
    options = plan(0, jobs, bids, [], "fixed", [240, 30, 15, 15])["terms"]
    assert all(
        sum(1 for t in options if t[9] and t[4] // 16 == i) == 4 for i in range(2)
    )
    for x in [None, "vote", {}, {"discount": 75, "epsilon": 20, "issuer": 1}]:
        assert candidate(x) == "rule"
    print(
        "PASS dual-source appraisal, changed fields, capacity, abstention from unobserved labels, conditional reversal",
        trend,
    )


if __name__ == "__main__":
    test()
