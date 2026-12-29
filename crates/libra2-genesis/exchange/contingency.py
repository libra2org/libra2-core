"""Planner proposals have neither evidence authority nor a transaction signer."""

from check import digest, verify, owner
import time


def recover(b):
    return [
        dict(
            id=j["terms"][0],
            stage=j["phase"],
            right=j["right"],
            supplier=j["supplier"],
            stock=j["terms"][2],
            deadline=j["terms"][5] + 5,
            exercised=j["permits"],
            conditional=bool(j["terms"][4] & 64 and not j["transferred"]),
        )
        for j in b["jobs"]
        if not j["applied"]
    ]


def options(b, t, bids, evidence):
    j = next(j for j in b["jobs"] if j["terms"] == t)
    assert len(bids) <= 5 and evidence in ("unknown", "absent", "started", "finished")
    left = t[5] + 5 - b["tick"]
    offers = {}
    for msg, sig in bids:
        net, rev, n, terms, until, mode, price, slots = msg
        assert [net, rev, terms] == [b["deployment"], b["rev"], t] and n in (3, 4)
        verify(b["keys"][owner(n)], "capacity", msg, sig)
        assert n not in offers and until > time.time_ns() // 1000
        if slots > 0 and mode == "accept":
            offers[n] = price
    wait = 0.4 * max(0, left - 1) - 0.02 * b["escrow"]
    # Both the original contingency clause and all new participants must agree.
    eligible = (
        j["phase"] in ("primary", "unknown_B")
        and not j["incident"]
        and t[4] & 64
        and not j["transferred"]
        and j["supplier"] == 2
        and 0 < left <= 2
        and offers == {3: j["price"] - 1, 4: 1}
        and not any(b["revoked"][2:])
    )
    value = 0.8 * (30 - j["price"]) - 0.15 - 0.01 * b["escrow"] if eligible else -30
    ask = max(0, value) * 0.6 - 0.1 if left > 0 else -1
    choices = {
        "started": "hold",
        "unknown": "request" if ask > wait else "hold",
        "finished": "finish_B",
        "absent": "rescue" if value > wait and eligible else "hold",
    }
    return dict(
        job=t[0],
        base=b["rev"],
        remaining=left,
        expected=[wait, ask, value],
        choices=choices,
        selected=choices[evidence],
        observation=evidence,
    )


def checked(b, t, bids, signal, proposal):
    assert type(proposal) == dict and len(proposal) == 7
    assert proposal == options(b, t, bids, signal)
    # A hint here cannot establish absence. The verifier always requires the
    # two durable receipts before compiling any actual takeover.
    return proposal["selected"]
