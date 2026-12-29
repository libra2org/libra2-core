"""The only inputs are released work, signed offers, realized history and current funds."""

from functools import lru_cache


def recover(b):
    return [
        [j["terms"][0], j["phase"]]
        for j in b["jobs"]
        if not j["applied"] and j["phase"] not in ("uncut", "unfinished")
    ]


def learn(b):
    # Delayed one shift. Unused or unobserved options provide no labels.
    history = []
    for j in b["jobs"]:
        t = j["terms"]
        if j["phase"] in ("accepted", "unfinished"):
            history.append(
                [
                    t[5],
                    int(j["paid"] != 1),
                    2 + t[4] // 16 if t[9] else 0,
                    int(j["paid"] > 1),
                ]
            )
    return history


def quote(i, jobs, cost, calendar):
    return [
        [
            k,
            lane,
            5 + int(cost[n] > 0) if i == 1 else 1 + int(cost[n] >= 2),
            0 if i == 1 else 4 + int(cost[n] > 0),
        ]
        for n, (k, _, lane, _) in enumerate(jobs)
        if lane in calendar
    ]


def candidate(x):
    if type(x) != dict or set(x) != {"discount", "epsilon"}:
        return "rule"
    d, e = x["discount"], x["epsilon"]
    if (
        type(d) != int
        or type(e) != int
        or d not in (25, 75, 100)
        or e not in (0, 10, 20)
    ):
        return "rule"
    return [d, e]


def estimate(tick, h, arm):
    p = (2 + sum(x[1] for x in h)) / (5 + len(h))
    if arm in ("off", "fixed"):
        return [0.4, 0.65, 0.65]
    decay = 1 if arm == "rule" else arm[0] / 100

    def posterior(i):
        sample = [
            (decay ** max(0, (tick - start) // 5 - 1), ok)
            for start, failed, k, ok in h
            if failed and k == i
        ]
        return (1 + sum(w * ok for w, ok in sample)) / (2 + sum(w for w, _ in sample))

    return [p, posterior(2), posterior(3)]


def choose(tick, jobs, bids, prob, cash, arm):
    # DP over primary lanes, both secondary capacities, cash and collateral.
    offers = {
        i: {k: (l, fee, alt) for k, l, fee, alt in rows} for _, i, _, rows in bids
    }
    buckets = {}
    for k, v, l, _ in jobs:
        if k not in offers[1]:
            continue
        assert offers[1][k][0] == l
        f = offers[1][k][1]
        options = buckets.setdefault(l, [])
        for i in [0, 2, 3]:
            if i and (arm == "off" or k not in offers[i]):
                continue
            p, z = offers[i][k][1:] if i else (0, 0)
            benefit = prob[0] * prob[i - 1] * (v + 4 - z) if i else 0
            marginal = benefit - p * 1.08 - (0.16 if i else 0)
            if i and arm != "fixed" and marginal <= 0:
                continue
            utility = (1 - prob[0]) * (v + 4 - f) - 2 + marginal
            if arm == "fixed":
                utility += 100 * bool(i)
            options.append(
                (utility, [k, 0, k, 0, l + 16 * (i == 3), tick, f, 2, p, z], i)
            )
    lanes = sorted(buckets)

    @lru_cache(None)
    def best(pos, c, d, money, bond):
        if pos == len(lanes) or bond < 2:
            return 0, []
        win = best(pos + 1, c, d, money, bond)
        for reward, t, i in buckets[lanes[pos]]:
            cost = t[6] + t[8]
            if money < cost or (i == 2 and not c) or (i == 3 and not d):
                continue
            score, tail = best(
                pos + 1, c - (i == 2), d - (i == 3), money - cost, bond - 2
            )
            if reward + score > win[0]:
                win = reward + score, [t] + tail
        return win

    # Above the maximum possible charge all remaining cash values are equivalent.
    return sorted(best(0, 4, 4, min(cash[0], 80), min(cash[1], 20))[1])


def plan(tick, jobs, bids, h, arm, cash):
    if arm not in ("off", "fixed", "rule") and (
        type(arm) != list
        or len(arm) != 2
        or candidate(dict(discount=arm[0], epsilon=arm[1])) != arm
    ):
        arm = "rule"
    pred = estimate(tick, h, arm)
    eps = arm[1] if isinstance(arm, list) else 0
    weights = [100 - eps, eps // 2, eps // 2]
    models = [pred, [pred[0], 0.99, 0.01], [pred[0], 0.01, 0.99]]
    options = [
        choose(tick, jobs, bids, p, cash, arm) if w else []
        for w, p in zip(weights, models)
    ]
    draw = jobs[0][3]
    index = 0 if draw < weights[0] else (1 if draw < 100 - eps // 2 else 2)
    terms = options[index]
    chance = [
        sum(w for w, rows in zip(weights, options) if t in rows) / 100 for t in terms
    ]
    return dict(terms=terms, prob=pred, selection=chance, mixture=weights, draw=draw)
