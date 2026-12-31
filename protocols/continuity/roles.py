"""XXII role graph and independent cost streams. All amounts in test octas."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "industry"))
from policy import (
    ZERO,
    LIMIT,
    CLIENTS,
    check,
    normalize,
    serial,
    witness,
    use_product,
    tariff,
    shortlist,
    sample,
    demand,
)
from turnover import interruption

PRIMES = ("forge", "mill", "entrant")
SHOPS = ("finish", "trim")
FIRMS = CLIENTS + PRIMES[:-1] + SHOPS + ("entrant",)
ROLES = {n: i for i, names in enumerate((CLIENTS, PRIMES, SHOPS), 1) for n in names}
NOMINEES = dict(zip(PRIMES, ("heir", "reserve", "standin")))
BACKUPS = tuple(NOMINEES.values())
KEEPERS = ("keeper", "relief")
OPERATORS = ("publisher", "registry", "steward") + KEEPERS + BACKUPS
ROUTES = {
    n: PRIMES if n in CLIENTS else SHOPS if n in PRIMES + BACKUPS else ()
    for n in FIRMS + BACKUPS
}
# Keep funding inside the inherited 32-transfer bootstrap limit.
# Only the entrant has full two-shop substitution after turnover.
for nominee in BACKUPS[:-1]:
    ROUTES[nominee] = SHOPS[:1]
ACTORS = OPERATORS + FIRMS + tuple(n + "-" + s for n in ROUTES for s in ROUTES[n])
SCENARIOS = (
    "healthy",
    "last",
    "gone",
    "fallback",
    "silent",
    "fixed",
    "unpaid",
    "stranger",
    "market",
    "split",
    "failed",
    "nosteward",
    "noheir",
)


def cost(seed, n):
    v = sample(seed, -1, n)
    if n in KEEPERS:
        return 91000 + v % 30001
    if n in PRIMES:
        return 155000 + v % 66000
    if n in SHOPS:
        return 70000 + v % 69000
    return 0


def opportunity(seed, epoch, n, kind):
    need = demand(seed, epoch, n)
    if kind != "market" and not epoch:
        need.update(
            local=620000,
            value=(
                690000
                if n == CLIENTS[0]
                and kind not in ("stranger", "failed", "nosteward", "noheir")
                else 100000
            ),
        )
    return need


def schedule(kind, m, goal, budget, base):
    if kind in ("unpaid", "stranger", "failed", "nosteward", "noheir"):
        return ZERO, 0, 0
    if kind == "fixed":
        return ZERO, 145000, 145000
    fee, who = min((b["price"], b["keeper"]) for b in m["bids"])
    # Risk budget is an ex ante mandate. No future outcomes enter the choice.
    ceiling = max(0, min(budget, min(goal["local"], goal["value"]) - 20000) - base)
    if kind == "market":
        ceiling = min(ceiling, goal["value"] // 4 if goal["value"] > 560000 else 0)
    return (who, fee, ceiling) if ceiling >= fee else (ZERO, 0, ceiling)
