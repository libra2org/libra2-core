"""Reprice finalized simulation rows without calling the route policy or cash updater."""

import hashlib, json
from science_router import Memory, retained


def require(ok):
    if not ok:
        raise ValueError("invalid research evidence")


def enc(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


def hash_(x):
    return hashlib.sha256(enc(x).encode()).hexdigest()


def audit(days, metrics, events, cash, arm, flags, rates):
    local, org, pool, adv, learn, scope, central, effort = flags
    claims = []
    firm = False
    gene = 0
    history = []
    active = [0, 0]
    paid = [0, 0]
    vendor = [0, 0]
    welfare = on = sheets = 0

    def balances():
        h = len(claims)
        collateral = sum(x[1] == 2 for x in claims)
        return [110 - 6 * (paid[i] + h) for i in (0, 1)] + [
            30 + 4 * vendor[0] - 2 * collateral,
            20 + 4 * vendor[1] - 2 * (h - collateral),
            10 + sum(paid),
            10 + sum(paid) - 4 * int(firm),
            10 - 4 * int(firm),
            8 * int(firm),
            14 * h,
        ]

    def release(tick):
        while claims and claims[0][0] <= tick:
            _, maker, quality = claims.pop(0)
            vendor[maker - 2] += quality
            paid[0] += int(quality >= 1)
            paid[1] += int(quality == 2)

    for event, (x, y, delay) in zip(events, days, strict=True):
        t = x.index
        release(t)
        require(event["before"] == balances() and event["tick"] == t)
        choice = event["choice"]
        name, _, cost, s, n, prob, charge = choice
        require(name == event["action"] and list(choice) in event["inference"])
        opening = name == "FORM"
        closing = event["closed"]
        if opening:
            require(org and not firm)
            gene += 1
            firm = True
        if name == "ENTERPRISE":
            require(firm)
        if closing:
            require(firm and not claims and not opening)
        require(gene == event["generation"])
        disburse = 300 * opening + 80 * closing + x.admin * firm
        if closing:
            firm = False
        fresh = [int(not x.remnant or active[i] < x.widths[i]) for i in range(2)]
        gross = 0
        joint = False
        quality = 0
        if s:
            require(
                s in (2, 3)
                and arm != "A"
                and x.affordable
                and name in ("POOL", "SPOT", "FORM", "ENTERPRISE")
            )
            mode = name in ("FORM", "ENTERPRISE")
            joint = cost == 730 + 2 * x.quality
            if joint:
                require(
                    pool
                    and x.shared
                    and sum(x.widths) <= 12
                    and n == 1
                    and sum(fresh) > 0
                )
            else:
                require(n == sum(fresh) and cost == 610 + 400 * n + 2 * x.quality)
            require((name == "POOL") == bool(not mode and joint))
            rate = rates[
                (
                    "direct"
                    if central
                    else "standing" if mode else "batch" if joint else "native"
                )
            ]
            require(
                charge == (12 if mode else x.discovery + 15 * joint) + 66 + 2 * rate
            )
            quality = y[s - 2]
            gross = (
                quality * x.value
                - (cost if quality else 100)
                - charge
                - 14 * (delay - 1)
            )
            claims.append((t + delay, s, quality))
            claims.sort()
            history.append(
                Memory(
                    t,
                    s,
                    int(quality > 0),
                    quality,
                    n,
                    sum(fresh) - n,
                    prob,
                    quality * x.value,
                    min(500, charge),
                    14 * (delay - 1),
                    int(opening),
                    int(closing),
                )
            )
        elif name != "DECLINE":
            require(local and n == sum(fresh))
            require(
                (name == "WAIT" and x.lead > 1 and not x.equipment)
                or (name == "LOCAL" and x.equipment)
            )
            quality = 2
            gross = 2 * x.value - 2 * x.local - 400 * n - 16 - 140 * int(name == "WAIT")
        if quality:
            sheets += n
            for i in (0, 1):
                active[i] = (
                    0
                    if joint
                    else 12 * fresh[i] + active[i] * (1 - fresh[i]) - x.widths[i]
                )
                require(active[i] >= 0)
        require(
            active == event["remaining"]
            and event["after"] == balances()
            and min(event["after"]) >= 0
            and sum(event["after"]) == 300
        )
        observed = gross - event["planning"] - disburse
        require(observed == event["realized"] and quality == event["quality"])
        welfare += observed
        on += quality
    release(100)
    if firm:
        welfare -= 80
        firm = False
    require(balances() == cash + [0, 0] and sum(cash) == 300)
    require(
        metrics["net"] == welfare
        and metrics["on"] == on
        and metrics["sheets"] == sheets
    )
    require(metrics["opened"] == metrics["closed"] == gene)
    return history


def attest(history, issuer, scope, now):
    """Issue a bounded synthetic capability summary from independent replay."""
    values = [list(v) for v in history if retained(v, now)]
    return dict(
        source=issuer,
        scope=scope,
        expires=now + 1,
        observed=values,
        forecasts=[v[6] for v in values],
        permissions=[],
        evidence=hash_([issuer, scope, now, values]),
    )


def import_view(proof, expected, scope, tick):
    # expected comes from authenticated evidence replay, never from the recipient.
    require(
        enc(proof) == enc(expected)
        and proof["scope"] == scope
        and proof["expires"] == tick + 1
    )
    result = [Memory(*v) for v in proof["observed"]]
    require(all(retained(v, tick) for v in result))
    require(proof == attest(result, proof["source"], scope, tick))
    return result
