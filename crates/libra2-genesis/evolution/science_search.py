"""Search a bounded economic parameter space. There are no signing or deployment capabilities."""

from random import Random
from statistics import fmean
from science_router import DEFAULT, BOUNDS, check
from science_history import ARMS, EQUAL, CASES, FUTURES, world, scenario
from science_review import require, audit, hash_, attest, import_view


def number(key, *labels):
    return int(hash_([key, *labels]), 16)


def value(m, field):
    return m[field] / m["demands"] / (100 if field == "net" else 1)


def strategy(i, params):
    check(params)
    return dict(
        id="s%02d" % i,
        version=1,
        parent="s00" if i else None,
        permitted=[
            "LOCAL",
            "WAIT",
            "DECLINE",
            "SPOT",
            "POOL",
            "FORM",
            "ENTERPRISE",
            "WIND_DOWN",
        ],
        bounds=BOUNDS,
        parameters=params,
        training="synthetic training" if i else "predefined",
        forecast="Noisy current signal plus recent confirmed calls. Horizon caps observed recurrence.",
        expected_advantage="Reduce bad swaps and premature formation",
        rollback="s00",
        promotion="research only",
    )


def population(key):
    r = Random(number(key, "strategy-generation"))
    members = [strategy(0, DEFAULT)]
    for i in range(1, 25):
        p = dict(DEFAULT)
        for k, (a, b) in BOUNDS.items():
            if r.random() < 0.65:
                p[k] = r.randint(a, b)
        members.append(strategy(i, p))
    require(len({hash_(k["parameters"]) for k in members}) == len(members))
    return members


def assess(param, histories):
    scores = []
    deliveries = []
    losses = 0
    for days in histories:
        m, _, _ = scenario(days, "H", param, EQUAL)
        scores.append(value(m, "net"))
        deliveries.append(value(m, "on"))
        losses += m["participant_loss"]
    return dict(net=fmean(scores), on=fmean(deliveries), losses=losses, n=len(scores))


def train(keys):
    members = population(keys["train"])
    for stage, count in [("train", 6), ("validate", 10)]:
        markets = [
            world(case, number(keys[stage], case, i))
            for case in CASES
            for i in range(count)
        ]
        if stage == "train":
            for member in members:
                member[stage] = assess(member["parameters"], markets)
            ranked = sorted(members[1:], key=lambda x: -x[stage]["net"])
            nominated = [members[0]] + ranked[:5]
        else:
            for member in nominated:
                member[stage] = assess(member["parameters"], markets)
    base = members[0]["validate"]
    eligible = []
    for row in nominated[1:]:
        v = row["validate"]
        row["qualified"] = v["net"] > base["net"] and v["on"] >= base["on"] - 0.03
        if row["qualified"]:
            eligible.append(row)
    best = max(eligible, key=lambda x: x["validate"]["net"]) if eligible else members[0]
    for member in members:
        member["state"] = (
            "frozen"
            if member is best
            else "parent" if member is members[0] else "rejected"
        )
    return dict(
        population=members,
        champion=best["id"],
        frozen=best["parameters"],
        validation=best["validate"],
        rollback="s00",
        search="24 bounded mutations. Top 5 by training welfare. Max validation welfare above parent at >= parent delivery minus .03. Parent fallback.",
        nominated=[m["id"] for m in eligible],
        approved="s00",
    )


def restore(registry, candidate):
    """Approved registry is a separate input, never updated from a policy proposal."""
    baseline = registry["population"][0]
    require(baseline["id"] == "s00" and baseline["parameters"] == DEFAULT)
    if candidate != baseline:
        return baseline
    return candidate


def forks(key, params):
    results = {}
    examples = {}
    transfers = {}
    sample = {}
    for replicate in range(32):
        initial = None
        for case in FUTURES:
            days = world(case, number(key, "pair", replicate), True)
            metrics, events, cash = scenario(days, "I", params, EQUAL, True)
            seen = audit(days, metrics, events, cash, "I", ARMS["I"], EQUAL)
            prefix = hash_(events[:5])
            if initial is None:
                initial = prefix
            require(initial == prefix)
            if not replicate:
                examples[case] = events
                proof = attest(
                    [o for o in seen if o.tick < 5],
                    "independent-service-review",
                    "aggregate",
                    5,
                )
                require(
                    len(import_view(proof, proof, "aggregate", 5))
                    == len(proof["observed"])
                )
                sample[case] = proof
            forms = [e["tick"] for e in events if e["formed"]]
            closes = [e["tick"] for e in events if e["closed"]]
            breakeven = next((e["tick"] for e in events if e["surplus"] >= 380), None)
            after = [e for e in events if e["tick"] >= 5]
            idle = next((e["tick"] - 5 for e in after if e["regret"] <= 25), None)
            results.setdefault(case, []).append(
                dict(
                    formation=forms,
                    closures=closes,
                    stranded_episodes=metrics["stranded"],
                    capital_seconds=metrics["capital"],
                    postponed=metrics["postpone"],
                    missed=metrics["missed"],
                    break_even=breakeven,
                    after_regret=sum(e["regret"] for e in after),
                    recovery_ticks=idle,
                    exposure=metrics["stranded"] * 8,
                    net=value(metrics, "net"),
                    prefix=prefix,
                )
            )
            for mode in ("fresh", "own", "transfer", "shared"):
                flags = list(ARMS["I"])
                flags[5] = mode
                m, _, _ = scenario(days, "I", params, EQUAL, flags=flags)
                transfers.setdefault(case, {}).setdefault(mode, []).append(
                    value(m, "net")
                )
    memories = {}
    for case, groups in transfers.items():
        memories[case] = {}
        for label, values in groups.items():
            deltas = [a - b for a, b in zip(values, groups["own"], strict=True)]
            memories[case][label] = dict(
                net=fmean(values),
                relative_to_reset=fmean(deltas),
                negative=sum(d < 0 for d in deltas),
            )
    return dict(
        example=examples,
        records=results,
        paired_roots=32,
        branches=list(FUTURES),
        prefix_length=5,
        prefix_equivalence=True,
        knowledge=memories,
        provenance=sample,
        metric="Ex post regret against feasible alternatives for this release, in cents. Recovery is first post-fork regret at or below .25. Branches share root histories.",
    )
