"""Evaluator only. No seeds, clocks, labels or latent outcomes in worker requests."""

from random import Random
from hashlib import sha256
import json
from allocation import candidate, quote, plan

CASES = ["independent", "reversal", "outage"]
ARMS = ["off", "fixed", "rule", "adaptive"]


def release(seed, case):
    r = Random(seed)
    ids = r.sample(range(30), 30)
    which = r.randrange(2)
    starts = r.choice([1, 2])
    result = []
    for w in range(3):
        jobs = []
        latent = {}
        cap = 8 if case == "outage" else 10
        providers = r.sample([1, 2, 3], 3)
        costs = [[r.choice([0, 0, 1, 1, 2]) for _ in range(10)] for _ in range(3)]
        calendars = [list(range(cap))] + [
            sorted(r.sample(range(cap), cap - 1)) for _ in range(2)
        ]
        storms = [r.random() < 0.55 for _ in range(3)]
        for j in range(10):
            k = ids[w * 10 + j]
            jobs.append([k, r.randint(14, 36), j % cap, r.randrange(100)])
            shared = storms[j % 3]
            if case == "outage":
                shared = j % 3 == 0 or shared
            lost = [r.random() < 0.4, r.random() < 0.32, r.random() < 0.32]
            if case != "independent":
                lost[0] = shared or r.random() < 0.09
                partner = which ^ (case == "reversal" and w >= starts)
                lost[1 + partner] = shared or r.random() < 0.08
                lost[2 - partner] = r.random() < 0.15 or (
                    case == "outage" and j % 3 == 0
                )
            latent[str(k)] = lost + [case == "outage" and j == 0]
        result.append(
            dict(
                jobs=jobs,
                order=providers,
                cost=costs,
                calendar=calendars,
                hidden=latent,
            )
        )
    return result


def private_score(world, arm):
    h = []
    reward = 0
    for w, frame in enumerate(world):
        tick = w * 5
        bids = [
            [
                "",
                i,
                tick,
                quote(i, frame["jobs"], frame["cost"][i - 1], frame["calendar"][i - 1]),
            ]
            for i in frame["order"]
        ]
        for t in plan(tick, frame["jobs"], bids, h, arm, [240, 30, 15, 15])["terms"]:
            i = 2 + t[4] // 16 if t[9] else 0
            failure = frame["hidden"][str(t[0])]
            ok = not failure[0] or (i and not failure[i - 1])
            reward += (
                int(bool(ok) and not failure[3])
                * next(a[1] for a in frame["jobs"] if a[0] == t[0])
                - t[8]
            )
            if not failure[3]:
                h.append([tick, int(failure[0]), i, int(bool(ok and failure[0]))])
    return reward


def train():
    scores = []
    for d in (25, 75, 100):
        for eps in (10, 20):
            proposal = candidate(dict(discount=d, epsilon=eps))
            scores.append(
                [
                    sum(
                        private_score(release("training/" + str(w), case), proposal)
                        for w in range(4)
                        for case in CASES
                    ),
                    proposal,
                ]
            )
    return dict(scores=scores, nominee=max(scores)[1])
