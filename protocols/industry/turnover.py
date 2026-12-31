"""Six-shift supplement. Only the environment injects faults. No dispatch of awards."""

from policy import ACTORS, OPERATORS, ROUTES, PRIMES, CLIENTS, SHOPS, demand

NOMINEES = dict(zip(PRIMES, ("heir", "reserve")))
BACKUPS = tuple(NOMINEES.values())
OFFICES = OPERATORS + ("reserve",)
NETWORK = dict(ROUTES, **dict.fromkeys(BACKUPS, SHOPS))
ACCOUNTS = ACTORS + ("reserve",) + tuple(n + "-" + s for n in BACKUPS for s in SHOPS)
SCENARIOS = ("control", "loss", "open", "dispute", "absent", "exhausted", "crash")


def opportunity(seed, shift, client, kind):
    need = demand(seed, shift, client)
    # Only open is observational. The paired stress exercises prime a
    # single first opportunity without fixing the outcome or the tariff.
    if shift == 0 and kind != "open":
        if client == CLIENTS[0] or kind == "dispute":
            need.update(local=620000, value=690000)
        else:
            need.update(value=100000)
    return need


def interruption(market, root):
    return next(
        (
            j
            for j in market["jobs"]
            if j["root"] == root
            and j["stage"] == 2
            and j["state"] == 5
            and not j["review"]
            and j["generation"] == 1
        ),
        None,
    )
