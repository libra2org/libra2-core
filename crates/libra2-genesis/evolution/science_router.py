"""Bounded selector. Inputs contain released offers and numeric observations only."""

from typing import NamedTuple

# Threshold units are hundredths, percentages, clock ticks or integer synthetic units.
BOUNDS = {
    "threshold": (0, 180),
    "horizon": (2, 9),
    "risk": (0, 90),
    "budget": (60, 260),
    "wait": (0, 1),
    "pool": (0, 1),
    "signal": (20, 90),
    "memory": (1, 7),
    "close": (1, 4),
    "liquidity": (0, 18),
    "formation": (0, 200),
}
DEFAULT = dict(
    threshold=25,
    horizon=4,
    risk=35,
    budget=190,
    wait=1,
    pool=1,
    signal=65,
    memory=4,
    close=2,
    liquidity=5,
    formation=70,
)


def check(p):
    if (
        type(p) != dict
        or set(p) != set(BOUNDS)
        or not all(
            type(p[k]) == int and lo <= p[k] <= hi for k, (lo, hi) in BOUNDS.items()
        )
    ):
        raise ValueError("strategy out of bounds")
    return p


class Release(NamedTuple):
    index: int
    value: int
    widths: tuple
    shared: bool
    remnant: bool
    local: int
    equipment: int
    discovery: int
    admin: int
    quality: int
    lead: int
    affordable: int
    advisory: tuple
    public_history: tuple
    inference: int


class Memory(NamedTuple):
    tick: int
    vendor: int
    accepted: int
    quality: int
    sheets: int
    saved: int
    forecast: int
    gross: int
    fee: int
    recovery: int
    formed: int
    closed: int


def retained(item, now):
    if type(item) != Memory or any(type(v) != int for v in item):
        raise ValueError("untrusted fields")
    if not (
        0 <= item.tick < now <= 32
        and item.vendor in (2, 3)
        and item.accepted in (0, 1)
        and item.quality in (0, 1, 2)
        and item.sheets in (0, 1, 2)
        and -2 <= item.saved <= 2
        and 0 <= item.forecast <= 100
        and 0 <= item.gross <= 10000
        and 0 <= item.fee <= 500
        and 0 <= item.recovery <= 500
        and item.formed in (0, 1)
        and item.closed in (0, 1)
    ):
        raise ValueError("invalid memory")
    return now - item.tick <= 7


def predict(x, history, flags, p, cheap):
    _, _, _, advisory, learn, mode, _, _ = flags
    sample = [[], []]
    if learn and not cheap:
        for item in history[-p["memory"] :]:
            if retained(item, x.index):
                sample[item.vendor - 2].append(item.quality)
    forecasts = []
    for i in range(2):
        base = 90 if advisory and x.advisory[i] else 55 if advisory else 77
        if learn and not cheap:
            evidence = sample[i]
            if mode == "shared":
                evidence = evidence + [x.public_history[i]]
            post = (600 + 100 * sum(evidence)) // (8 + 2 * len(evidence))
            base = (base * p["signal"] + post * (100 - p["signal"])) // 100
        forecasts.append(base)
    return forecasts


def route(x, history, flags, p, rates, cash, rem, active, idle, recurrences):
    local, organization, pool, _, _, _, central, budget = flags
    # Remnants belong to each customer and remain usable only by that customer.
    new = [int(not x.remnant or r < w) for r, w in zip(rem, x.widths)]
    sheets = sum(new)
    localcost = 2 * x.local + 400 * sheets + 16
    localgain = 2 * x.value - localcost
    # Cap marginal search effort at the value of avoiding a difficult production choice.
    cheap = budget == "rule" or (
        budget == "adaptive" and (x.inference > 60 or localcost < 980 or x.lead < 2)
    )
    planning = 1 if cheap else x.inference
    forecasts = predict(x, history, flags, p, cheap)
    offers = [("DECLINE", 0, 0, 0, 0, 0, 0)]
    if local and x.equipment:
        offers.append(("LOCAL", localgain, localcost, 0, sheets, 100, 0))
    if local and p["wait"] and x.lead > 1 and not x.equipment:
        offers.append(("WAIT", localgain - 140, localcost + 140, 0, sheets, 100, 0))
    feasible = min(cash[:2]) >= 6 + p["liquidity"] and x.affordable
    if feasible:
        for vendor, pr in enumerate(forecasts, 2):
            if cash[vendor] < 2:
                continue
            # Spot service always available subject to the same calendars and price bound.
            for joint in (False, True):
                if joint and not (
                    pool
                    and p["pool"]
                    and x.shared
                    and sum(x.widths) <= 12
                    and sheets >= 1
                ):
                    continue
                material = 1 if joint else sheets
                factory = (330 if joint else 610) + 400 * material + 2 * x.quality
                enforcement = (
                    rates["direct"]
                    if central
                    else rates["batch"] if joint else rates["native"]
                ) * 2
                search = x.discovery + (15 if joint else 0)
                # Discovery budget is a policy restriction, independent of the treasury.
                if search > p["budget"]:
                    continue
                for standing in (False, True) if organization else (False,):
                    if standing and not active and min(cash[5:]) < 4:
                        continue
                    talk = 12 if standing else search
                    signature = (
                        rates["standing"] * 2
                        if not central and standing
                        else enforcement
                    )
                    fixed = (
                        talk + signature + 20 + 32 + 14
                    )  # coordination, verification, capital
                    action = (
                        ("ENTERPRISE" if active else "FORM")
                        if standing
                        else ("POOL" if joint else "SPOT")
                    )
                    hurdle = 0
                    if standing:
                        expected = min(p["horizon"], 1 + recurrences)
                        hurdle = x.admin + (
                            0 if active else (380 + p["formation"]) // expected
                        )
                        if fixed + hurdle >= search + enforcement + 66:
                            continue
                    expected = (
                        (pr * (2 * x.value - factory) - (100 - pr) * (100 + p["risk"]))
                        // 100
                        - fixed
                        - hurdle
                    )
                    # Only the policy hurdle changes ranking. It is never a transfer.
                    if joint:
                        expected -= p["threshold"]
                    if cheap and (pr < 70 or expected < 100):
                        continue
                    offers.append(
                        (action, expected, factory, vendor, material, pr, fixed)
                    )
    best = max(offers, key=lambda a: a[1])
    alternative = max(
        (a for a in offers if a[0] not in ("POOL", "FORM", "ENTERPRISE")),
        key=lambda a: a[1],
    )
    close = (
        active and best[0] != "ENTERPRISE" and (idle + 1 >= p["close"] or x.admin > 135)
    )
    return best, alternative, new, planning, close, cheap, offers
