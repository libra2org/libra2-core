"""Bounded proposals. Only public offers, released signals and observed outcomes enter.

The process owns no authority. A proposed exchange must still obtain every
affected owner's consent on the same revision before any rights can move.
"""

import json
import math
import sys

SUPPLIERS = ("C", "D", "E")
LIVE = "ABCDEFG"
# A weighted prior with three equivalent observations. No historical worker state.
DECAY = 0.89
EXPLORE = 6
MAX_JOBS = 4


def posterior(history, supplier):
    # Weight by arrival time, without treating unexercised capacity as a failure.
    sample = [
        (len(history) - i - 1, int(label))
        for i, (lost, chosen, label) in enumerate(history)
        if lost and chosen == supplier and label is not None
    ]
    # Require at least three past and two recent labels before a surprise reset.
    change = False
    if len(sample) >= 5:
        old = sample[-8:-2]
        change = (
            abs(sum(v for _, v in old) / len(old) - sum(v for _, v in sample[-2:]) / 2)
            >= 0.65
        )
    active = sample[-2:] if change else sample
    weights = [(DECAY**age, value) for age, value in active]
    n = sum(w for w, _ in weights)
    p = (2 + sum(w * value for w, value in weights)) / (3 + n)
    return dict(
        p=p,
        sd=math.sqrt(p * (1 - p) / (4 + n)),
        support=len(sample),
        weight=n,
        reset=change,
    )


def feasible(jobs, capacity, budget):
    """Enumerate all assignments in a bounded window. One slot includes its bond."""
    remaining = capacity.copy()
    ids = [j["id"] for j in jobs]

    def search(pos, money, prefix):
        if pos == len(jobs):
            yield dict(zip(ids, prefix))
            return
        for name, (fee, _) in sorted(jobs[pos]["offers"].items()):
            if remaining.get(name, 0) and money >= fee:
                remaining[name] -= 1
                yield from search(pos + 1, money - fee, prefix + [name])
                remaining[name] += 1
        yield from search(pos + 1, money, prefix + [""])

    return search(0, budget, [])


def covered(a):
    return {k for k, s in a.items() if s}


def verify(jobs, capacity, budget, choice, required=None):
    """Check an untrusted proposed allocation without the search code."""
    if not 1 <= len(jobs) <= MAX_JOBS or type(budget) is not int or budget < 0:
        raise ValueError("invalid envelope")
    ids = [j["id"] for j in jobs]
    if len(set(ids)) != len(ids) or set(choice) != set(ids):
        raise ValueError("missing, duplicated or invented job")
    if required is not None and covered(choice) != required:
        raise ValueError("changed coverage")
    if any(
        s not in SUPPLIERS or type(n) is not int or n < 0 for s, n in capacity.items()
    ):
        raise ValueError("invalid capacity")
    used = dict.fromkeys(SUPPLIERS, 0)
    total = 0
    for j in jobs:
        if not isinstance(j["value"], (float, int)) or not 0 < j["value"] <= 10000:
            raise ValueError("invalid demand")
        for s, terms in j["offers"].items():
            if (
                s not in SUPPLIERS
                or len(terms) != 2
                or any(type(x) is not int or not 0 <= x <= 10000 for x in terms)
            ):
                raise ValueError("invalid offer")
        if any(
            s not in SUPPLIERS or not 0 <= q <= 1
            for s, q in j.get("signal", {}).items()
        ):
            raise ValueError("invalid risk advisory")
        s = choice[j["id"]]
        if s == "":
            continue
        if s not in j["offers"]:
            raise ValueError("unauthorized supplier")
        used[s] += 1
        total += j["offers"][s][0]
        if used[s] > capacity.get(s, 0) or total > budget:
            raise ValueError("capacity, collateral or premium exceeded")
    return total


def fixed_score(j, s):
    # Previous fixed policy's nominal rescue gain, after reserving primary lanes.
    fee, strike = j["offers"][s]
    return 0.4 * 0.65 * (j["value"] + 4 - strike) - 1.08 * fee - 0.16


def plan(arm, jobs, history, capacity, budget, *, prior=None, draw=99):
    """A..G only. A public risk advisory can arrive before E/G exchanges.

    history triples are (primary_failed, selected_name_or_empty, observed_rescue).
    A missing proof is None. A primary success never supplies a rescue label.
    draw is an independent uniform integer in [0,99]. Return no executable rights.
    """
    if arm not in tuple(LIVE) or type(draw) is not int or not 0 <= draw < 100:
        raise ValueError("invalid live policy or draw")
    if prior is not None and arm not in ("E", "G"):
        raise ValueError("this policy cannot request an exchange")
    if len(history) > 256 or any(
        failed not in (True, False, None)
        or chosen not in ("", *SUPPLIERS)
        or (ok is not None and (ok not in (True, False) or not failed or not chosen))
        for failed, chosen, ok in history
    ):
        raise ValueError("invalid observations")
    empty = {j["id"]: "" for j in jobs}
    verify(jobs, capacity, budget, empty)
    table = list(feasible(jobs, capacity, budget))

    def total(assignment, reward):
        return sum(reward(j, assignment[j["id"]]) for j in jobs if assignment[j["id"]])

    baseline = max(table, key=lambda a: (len(covered(a)), total(a, fixed_score)))
    required = covered(baseline)
    if prior is not None:
        verify(jobs, capacity, budget, prior, required if arm == "E" else None)
        required = covered(prior)
    known = [x for x, _, _ in history if x is not None]
    risk = (2 + sum(known)) / (5 + len(known))
    estimates = {s: posterior(history, s) for s in SUPPLIERS}
    predicted = {}
    gain = {}
    for j in jobs:
        k = j["id"]
        predicted[k], gain[k] = {}, {}
        for s, (fee, strike) in j["offers"].items():
            # Rescue is conditional on loss of the primary. A correlated impairment
            # can be predictive even when the supplier's marginal reliability is high.
            model = estimates[s]
            survival = 1 - j.get("signal", {}).get(s, 0)
            p = model["p"] * survival
            predicted[k][s] = p
            cautious = max(0, p - 0.35 * model["sd"] * survival)
            gain[k][s] = (
                risk * cautious * (j["value"] + 4 - strike)
                - fee * 1.02
                - 0.18
                - 0.02 * strike
            )

    def utility(j, s):
        k = j["id"]
        return gain[k][s] - (0.32 if prior and prior[k] != s else 0)

    def cost(j, s):
        fee, strike = j["offers"][s]
        return -(fee + 0.4 * strike)

    chance = 1.0
    exploration = False
    if arm == "A":
        choice = empty
    elif arm == "B":
        choice = baseline
    elif arm == "F":
        choice = {k: s if s and gain[k][s] > 0 else "" for k, s in baseline.items()}
    else:
        eligible = (
            table
            if arm == "G" and prior is None
            else [a for a in table if covered(a) == required]
        )
        score = cost if arm == "C" else utility
        choice = max(eligible, key=lambda a: total(a, score))
        if prior is not None:
            if total(choice, score) <= total(prior, score) + 0.12:
                choice = prior
        elif arm != "C":
            # Explore only by reallocating the same portfolio. Log the actual
            # portfolio probability including overlap with the greedy decision.
            greedy = choice
            explore = max(
                (a for a in eligible if covered(a) == covered(greedy)),
                key=lambda a: (
                    total(a, lambda _, s: estimates[s]["sd"]),
                    total(a, score),
                ),
            )
            exploration = draw < EXPLORE
            if exploration:
                choice = explore
            chance = (
                1
                if explore == greedy
                else (EXPLORE if exploration else 100 - EXPLORE) / 100
            )
    held = verify(
        jobs,
        capacity,
        budget,
        choice,
        required if arm in "CDE" or prior is not None else None,
    )
    return dict(
        assignment=choice,
        premium=held,
        probability=chance,
        explore=exploration,
        primary_risk=risk,
        estimates=estimates,
        predicted=predicted,
        gains=gain,
    )


if __name__ == "__main__":
    # A single stateless request per line. The evaluator never sends latent
    # failures, future advisories, scenario names, seeds or oracle decisions.
    for line in sys.stdin.buffer:
        print(json.dumps(plan(**json.loads(line)), allow_nan=False), flush=True)
