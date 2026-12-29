"""VIII economic proposals. No key, journal writer, evaluator or host access."""

from itertools import product
from math import ceil
from typing import NamedTuple

# standing, advisory, exchange, learned
CELLS = {
    "C": (0, 1, 0, 0),
    "D": (0, 1, 1, 0),
    "E": (1, 1, 1, 0),
    "F": (1, 0, 1, 1),
    "G": (1, 1, 1, 1),
}
for flags in product((0, 1), repeat=4):
    if flags not in CELLS.values():
        CELLS["x" + "".join(map(str, flags))] = flags
CELLS.update(
    {
        "A": (0, 1, 0, 0),
        "B": (0, 1, 1, 1),
        "fresh": CELLS["G"],
        "rules": CELLS["E"],
        "priced": CELLS["E"],
    }
)


def admission(volume, price, fee, rate, overhead, risk, policy):
    """Before any outcomes. Compare replacing repeated searches with annual fees.
    Outside options are incremental returns relative to negotiating every time.
    """
    seats = []
    for name, premium, confidence in (("lean", 0, 0.73), ("resilient", 35, 0.88)):
        chance = max(0.1, confidence - risk)
        margin = (price - fee - 2) * chance - 1
        # Costs and gains in hundredths. Each member values their own saved time.
        avoided = volume * (rate - 16)
        fixed = overhead + premium + 80 + volume * 8
        extra = round((confidence - 0.73) * volume * (price - fee - 2) * 100)
        risk_charge = (
            round((1 - chance) * 100 * volume**0.5) if policy == "robust" else 0
        )
        incremental = avoided + extra - fixed - risk_charge
        votes = []
        for member, share, budget in (("B", 0.5, 8), ("F", 0.25, 4), ("G", 0.25, 4)):
            value = round(incremental * share) - ceil(volume * budget * 0.3)
            votes.append((member, value, value >= 0 and margin >= 0))
        seats.append(
            dict(
                team=name,
                obligation=fixed,
                advantage=incremental,
                margin=margin,
                votes=votes,
                outside="single contracts",
            )
        )
    eligible = [x for x in seats if all(y[2] for y in x["votes"])]
    chosen = (
        (
            min(eligible, key=lambda x: x["obligation"])
            if policy == "cheap"
            else max(eligible, key=lambda x: x["advantage"])
        )
        if eligible
        else None
    )
    return seats, chosen


class Outcome(NamedTuple):
    revision: int
    party: int
    ready: int  # observed capacity, distinct from quality or lateness


class Risk:
    """A discounted Beta estimate over observed calls only. Never accepts prose."""

    def __init__(self):
        self.samples = [[], []]
        self.revision = -1

    def ingest(self, event):
        if (
            type(event) != Outcome
            or any(type(x) != int for x in event)
            or event.revision <= self.revision
            or event.party not in (2, 3)
            or event.ready not in (0, 1)
        ):
            raise ValueError("bad release")
        self.samples[event.party - 2].append(event.ready)
        self.revision = event.revision

    def predict(self, advisory, learned):
        forecasts = []
        for i, sample in enumerate(self.samples):
            observed = sample[-6:] if learned else ()
            mean = (3 + sum(observed)) / (4 + len(observed))
            # Public advisory is noisy. No outcomes of current requests are inputs.
            if advisory:
                mean = 0.5 * mean + 0.5 * (0.92 if advisory[i] else 0.29)
            forecasts.append(round(mean, 4))
        return tuple(forecasts)


class Proposal(NamedTuple):
    revision: int
    expires: int
    action: str
    cost: int
    benefit: int
    authority: tuple
    probability: tuple
    alternatives: tuple


def propose(revision, probability, fee, value, consent, rules=False):
    """Compare transfer before work. The earned original premium is sunk."""
    choices = [("keep", probability[0], 0)]
    if consent:
        choices.append(("transfer", probability[1], 28))
    if rules:
        best = choices[-1] if probability[0] < 0.6 else choices[0]
    else:
        best = max(choices, key=lambda x: x[1] * (value - 520) - x[2])
    return Proposal(
        revision,
        revision + 1,
        best[0],
        (fee + 2) * 100 + best[2],
        round(value * best[1]),
        ("B", "C", "D") if best[0] == "transfer" else ("B", "C"),
        probability,
        tuple(x[0] for x in choices),
    )


def validate(p, rev, price, value, consent):
    if (
        type(p) != Proposal
        or any(type(x) != float or not 0 <= x <= 1 for x in p.probability)
        or len(p.probability) != 2
    ):
        raise ValueError("proposal schema")
    if not any(
        p == propose(rev, p.probability, price, value, consent, k)
        for k in (False, True)
    ):
        raise ValueError("unavailable operation")
    return p.action
