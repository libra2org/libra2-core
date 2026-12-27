"""Shared rolling allocation, bounded to ten jobs and ten lanes at each arrival."""

from functools import lru_cache
from math import sqrt


def quote(role, demand, costs, adaptive, experience):
    result = []
    for job, cost in zip(demand, costs):
        i, loss, signal, common, lanes, cap = job
        floor = 1 + cost if role == 2 else 2 + cost
        # Narrow approved specialization: shade one unit on busy lanes only.
        busy = adaptive and experience[0] >= 5 and experience[1] * 4 > experience[0] * 3
        price = floor + int(busy and floor < (3 if role == 2 else 5))
        if price > (min(cap, 3) if role == 2 else min(cap, 5)):
            continue
        result.append([i, price, lanes])
    return result


def value(job, state, fee, ask, arm):
    i, loss, risk, common, lanes, cap = job
    n, failed, observed, usable = state
    p = (risk / 100 * 6 + failed) / (6 + n)
    # Exclude availability observations from the independent regime when
    # suppliers share a newly announced common point of failure.
    if common >= 70:
        observed, usable = 0, 0
    q = ((1 - common / 100) * 5 + usable) / (5 + observed)
    if arm != "learn":
        p, q = risk / 100, 1 - common / 100
    # No observations of unused standby are silently counted as successes.
    estimate = p * q * (loss - 2) - 0.06 * fee - 0.2
    uncertainty = loss * (
        sqrt(p * (1 - p) / (6 + n + 1)) + p * sqrt(q * (1 - q) / (5 + observed + 1))
    )
    buy = bool(ask and arm != "off" and (arm == "fixed" or estimate >= ask))
    return [
        i,
        round(p, 5),
        round(q, 5),
        round(estimate - uncertainty, 4),
        round(estimate + uncertainty, 4),
        buy,
        ask,
        round(estimate, 4),
    ]


def plan(tick, jobs, offers, history, arm):
    assert len(jobs) <= 10 and arm in ("fixed", "off", "learn")
    main, spare = [{i: (price, slots) for i, price, slots in side} for side in offers]
    available = []
    estimates = []
    for job in jobs:
        i, loss, signal, common, lanes, cap = job
        if i not in main:
            continue
        fee, slots = main[i]
        ask, backup = spare.get(i, (0, []))
        v = value(job, history, fee, ask, arm)
        estimates.append(v)
        choices = []
        for lane in set(slots) & set(lanes):
            option = int(v[5] and lane in backup and fee + ask <= cap)
            utility = loss - fee - (ask if option else 0) - 0.15 * fee
            if utility > 0:
                choices.append(
                    (
                        utility,
                        [i, 0, i, 0, lane, tick, fee, 2, ask * option, 2 * option],
                    )
                )
        available.append(choices)

    @lru_cache(None)
    def solve(j, busy):
        if j == len(available):
            return (0, [])
        best = solve(j + 1, busy)
        for gain, t in available[j]:
            bit = 1 << t[4]
            if not busy & bit:
                val, rows = solve(j + 1, busy | bit)
                best = max(best, (gain + val, [t] + rows))
        return best

    return dict(
        terms=sorted(solve(0, 0)[1]),
        estimates=estimates,
        policy=arm,
        alternatives=["local", "decline", "uninsured", "standby"],
        states=solve.cache_info().currsize,
    )


def recover(b):
    # Stateless replacement reconstructs the set from the verified book.
    return [
        [
            j["terms"][0],
            j["phase"],
            j["terms"][5] + (3 if j["phase"] == "primary" else 5),
        ]
        for j in b["jobs"]
        if j["phase"] not in ["uncut", "unfinished"] and not j["applied"]
    ]
