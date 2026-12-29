"""Synthetic finite-capital reference economy. The oracle never calls the planner."""

from random import Random
from science_router import Memory, Release, check, route

CASES = (
    "stable",
    "irregular",
    "brief",
    "long",
    "decline",
    "reversal",
    "outages",
    "late",
    "thin",
    "shock",
    "search",
    "frictionless",
    "overhead",
    "competition",
    "pooling",
    "scarcity",
    "remnants",
    "setup",
    "collapse",
    "capability",
    "regime",
    "rivals",
    "refusal",
    "inference",
    "growth",
)
FUTURES = (
    "growth",
    "collapse",
    "stable",
    "decline",
    "capability",
    "outages",
    "shock",
    "frictionless",
)
INITIAL = (110, 110, 30, 20, 10, 10, 10)
EQUAL = dict(direct=18, replicated=18, native=18, batch=18, standing=18)
NAMES = dict(
    A="Independent local with remnant reuse",
    B="Central with matched pooling",
    C="Decentralized per-order",
    D="Decentralized local or contract",
    E="Selective pooling",
    F="Standing option with fallback",
    G="Online selective",
    H="Frozen evolutionary challenger",
    I="Adaptive hybrid",
    J="Offline upper bound",
)
# local, organization, pool, advisory, learn, memory, central, compute
ARMS = {
    "A": (1, 0, 0, 1, 0, "fresh", 0, "rule"),
    "B": (1, 1, 1, 1, 1, "shared", 1, "adaptive"),
    "C": (0, 0, 0, 1, 0, "fresh", 0, "full"),
    "D": (1, 0, 0, 1, 0, "fresh", 0, "full"),
    "E": (1, 0, 1, 1, 0, "fresh", 0, "full"),
    "F": (1, 1, 1, 1, 0, "fresh", 0, "full"),
    "G": (1, 0, 1, 1, 1, "own", 0, "full"),
    "H": (1, 1, 1, 1, 1, "transfer", 0, "full"),
    "I": (1, 1, 1, 1, 1, "shared", 0, "adaptive"),
    "rule": (1, 1, 1, 1, 0, "fresh", 0, "rule"),
}


# direct policy A owns no external service rights in this treatment.
def world(case, seed, branch=False):
    rng = Random(seed)
    phase = rng.randint(0, 1)
    length = 12 if branch or case == "long" else 4 if case == "brief" else 8
    days = []
    for t in range(length):
        k = "recurring" if branch and t < 5 else case
        switched = t >= (5 if branch else length // 2)
        if k == "collapse" and switched and t % 3 != 2:
            continue
        if k == "irregular" and t > 0 and rng.random() < 0.35:
            continue
        widths = (rng.randint(4, 8), rng.randint(4, 8))
        if k in ("recurring", "pooling", "growth", "search", "setup", "remnants"):
            widths = (7, 5)
        shared = rng.random() > (0.04 if k != "refusal" else 0.83)
        if k == "regime" and switched:
            shared = False
        if k == "stable":
            shared = True
        remnant = k not in ("scarcity", "recurring") and rng.random() < (
            0.98 if k == "remnants" else 0.61
        )
        v = 950 if k == "thin" else rng.randrange(1550, 2400, 50)
        local = rng.randint(200, 810)
        if k in ("recurring", "setup", "growth"):
            local = 785
        if k == "capability" and switched:
            local = 110
        if k == "regime" and switched:
            local = 135
        equipment = int(rng.random() > (0.62 if k == "scarcity" else 0.07))
        search = {
            "search": 180,
            "frictionless": 8,
            "setup": 165,
            "recurring": 155,
            "growth": 165,
            "rivals": 48,
        }.get(k, rng.randrange(50, 151))
        admin = 230 if k == "overhead" else 22
        quality = (
            20
            if k not in ("competition", "rivals")
            else min(rng.randint(18, 50), rng.randint(12, 54))
        )
        lead = 1 if rng.random() < 0.29 else 2
        ceiling = not (k == "shock" and switched and t % 3 != 1)
        risk = [0.92, 0.62]
        if k == "decline" and switched:
            risk[0] = 0.24
        if phase ^ (k == "reversal" and switched):
            risk.reverse()
        down = rng.random() < (0.48 if k == "outages" else 0.03)
        success = tuple(int(rng.random() < p and not down) for p in risk)
        notice = tuple(int(bool(z) ^ (rng.random() < 0.22)) for z in success)
        shared_report = tuple(2 * int(rng.random() < p) for p in risk)
        partial = rng.random() < 0.055
        delay = 4 if k == "late" else rng.choice([1, 1, 1, 2])
        x = Release(
            t,
            v,
            widths,
            shared,
            remnant,
            local,
            equipment,
            search,
            admin,
            quality,
            lead,
            ceiling,
            notice,
            shared_report,
            95 if k == "inference" else 5,
        )
        days.append((x, tuple(s * (2 - int(partial)) for s in success), delay))
    return days


def realized(offer, x, outcomes):
    kind, _, cost, supplier, _, _, fixed = offer
    if kind == "DECLINE":
        return 0, 0, 0
    if not supplier:
        return 2 * x.value - cost, 2, 0
    hit = outcomes[supplier - 2]
    waste = 100 if not hit else 0
    return hit * x.value - (cost if hit else waste) - fixed, hit, waste


def invariant(bal, bonds, held):
    if (
        min(bal) < 0
        or min(bonds) < 0
        or held < 0
        or sum(bal) + sum(bonds) + held != 300
    ):
        raise ValueError("money")


def scenario(days, arm, p, rates, detail=False, flags=None):
    check(p)
    flags = flags or ARMS[arm]
    cash = list(INITIAL)
    pending = []
    bond = [0, 0]
    held = 0
    rem = [0, 0]
    history = []
    company = 0
    generation = 0
    idle = 0
    recurring = 0
    surplus = 0
    events = []
    members = [0] * 7
    totals = dict.fromkeys(
        (
            "net",
            "gross",
            "on",
            "sheets",
            "external",
            "planning",
            "search",
            "enforce",
            "opened",
            "closed",
            "stranded",
            "formation",
            "upkeep",
            "waste",
            "recovery",
            "switch",
            "predicted",
            "realized",
            "absolute",
            "cooperation",
            "capital",
            "cheap",
            "waiting",
            "postpone",
            "missed",
            "low",
            "participant_loss",
            "operating",
            "local",
            "joint",
            "lost",
            "material_savings",
            "verified",
            "incorrect",
            "abstain",
            "profit",
        ),
        0,
    )
    totals["demands"] = 2 * len(days)
    m = totals

    def release(t):
        nonlocal pending, held
        while pending and pending[0][0] <= t:
            _, vendor, n = pending.pop(0)
            held -= 14
            cash[0] += 6 * (not n)
            cash[1] += 6 * (n < 2)
            cash[vendor] += 2 + 4 * n
            cash[4] += n
            cash[5] += n
            invariant(cash, bond, held)

    def dissolve():
        nonlocal company
        for i in (0, 1):
            cash[5 + i] += bond[i]
            bond[i] = 0
        m["closed"] += 1
        company = 0

    for step, (x, hidden, delay) in enumerate(days):
        release(x.index)
        if flags[5] == "fresh":
            history = []
        if x.index == 4:
            if flags[5] == "own":
                history = []
            else:
                history = list(history)
        affordable = x.affordable and arm != "A"
        visible = x._replace(affordable=affordable)
        choice, alt, new, planning, close, cheap, offers = route(
            visible, history, flags, p, rates, cash, rem, company, idle, recurring
        )
        action, forecast, production, vendor, sheets, prob, over = choice
        close = bool(close and not pending)
        joint = bool(vendor and production == 330 + 400 + 2 * x.quality)
        start = action == "FORM"
        if detail:
            before = cash[:] + [sum(bond), held]
        # Only the independent evaluator touches current unobserved labels.
        realized_net, hit, waste = realized(choice, x, hidden)
        fallback, _, _ = realized(alt, x, hidden)
        if start:
            company = 1
            generation += 1
            cash[5] -= 4
            cash[6] -= 4
            bond = [4, 4]
            m["opened"] += 1
            surplus = 0
        fee = 300 * int(start) + 80 * int(close) + company * x.admin
        m["formation"] += 300 * int(start) + 80 * int(close)
        m["upkeep"] += company * x.admin
        if company:
            m["capital"] += 8
        if close:
            m["stranded"] += int(surplus < 380)
            dissolve()
        if action in ("FORM", "ENTERPRISE"):
            saving = x.discovery - 12 - x.admin
            surplus += saving
            idle = 0
            m["operating"] += saving
        else:
            idle += 1
        if vendor:
            cash[0] -= 6
            cash[1] -= 6
            cash[vendor] -= 2
            held += 14
            pending.append((x.index + delay, vendor, hit))
            pending.sort()
            invariant(cash, bond, held)
            m["external"] += 1
            m["lost"] += 2 - hit
            m["switch"] += int(action == "ENTERPRISE" and surplus < 0)
            m["capital"] += 14 * delay
            # A reservation is priced for its first tick, true extension is charged later.
            overrun = 14 * (delay - 1)
            realized_net -= overrun
            if alt[3]:
                fallback -= overrun
            m["recovery"] += overrun
            m["search"] += x.discovery if not action in ("FORM", "ENTERPRISE") else 12
            m["enforce"] += 2 * (
                rates["direct"]
                if flags[6]
                else (
                    rates["standing"]
                    if action in ("FORM", "ENTERPRISE")
                    else rates["batch"] if action == "POOL" else rates["native"]
                )
            )
            history.append(
                Memory(
                    x.index,
                    vendor,
                    int(hit > 0),
                    hit,
                    sheets,
                    sum(new) - sheets,
                    prob,
                    hit * x.value,
                    min(over, 500),
                    overrun,
                    int(start),
                    int(close),
                )
            )
            # Ownership stays with Y for partial failures. No re-execution occurs.
            if hit:
                for i in (0, 1):
                    rem[i] = (
                        0
                        if joint
                        else 12 - x.widths[i] if new[i] else rem[i] - x.widths[i]
                    )
            members[vendor] -= production if hit else waste
            members[5] -= over + overrun
        elif hit:
            m["local"] += 1
            for i in (0, 1):
                rem[i] = 12 - x.widths[i] if new[i] else rem[i] - x.widths[i]
                members[i] -= x.local + 400 * new[i] + 8 + 70 * int(action == "WAIT")
        else:
            m["abstain"] += 1
        members[0] += x.value * int(hit >= 1)
        members[1] += x.value * int(hit >= 2)
        members[5] -= fee + planning
        actual = realized_net - fee - planning
        if action in ("POOL", "FORM", "ENTERPRISE"):
            pred = forecast - alt[1]
            actualdiff = realized_net - fee - fallback
            m["predicted"] += pred
            m["realized"] += actualdiff
            m["absolute"] += abs(pred - actualdiff)
            m["cooperation"] += 1
            m["incorrect"] += int(actualdiff < 0)
        if not x.affordable or min(cash[:2]) < 6 + p["liquidity"] and not vendor:
            m["low"] += 1
        if detail:
            gains = [realized(o, x, hidden)[0] for o in offers]
            m["missed"] += int(max(gains) > realized_net and not vendor)
            m["postpone"] += int(action == "WAIT") * max(0, max(gains) - realized_net)
            events.append(
                dict(
                    tick=x.index,
                    release=x,
                    before=before,
                    choice=choice,
                    alternative=alt,
                    action=action,
                    planning=planning,
                    formed=start,
                    closed=bool(close),
                    generation=generation,
                    surplus=surplus,
                    remaining=rem[:],
                    after=cash[:] + [sum(bond), held],
                    quality=hit,
                    realized=actual,
                    fee=fee,
                    delay=delay,
                    released_outcomes=hidden,
                    prior=bool(x.index == 4),
                    inference=forecasts_for(offers),
                    counterfactual=fallback,
                    regret=max(0, max(gains) - realized_net),
                )
            )
        recurring = (
            recurring + 1
            if x.shared and sum(x.widths) <= 12 and x.local > 300
            else max(0, recurring - 1)
        )
        m["net"] += actual
        m["gross"] += hit * x.value
        m["on"] += hit
        m["verified"] += hit
        m["sheets"] += sheets * int(hit > 0)
        m["waste"] += waste
        m["planning"] += planning
        m["material_savings"] += int(hit > 0) * (sum(new) - sheets)
        m["joint"] += int(joint)
        m["cheap"] += int(cheap)
        m["waiting"] += int(action == "WAIT")
        invariant(cash, bond, held)
    release(100)
    if company:
        dissolve()
        m["formation"] += 80
        m["net"] -= 80
        members[5] -= 80
        m["stranded"] += int(surplus < 380)
    invariant(cash, bond, held)
    for i, z in enumerate("XYABWFG"):
        members[i] += (cash[i] - INITIAL[i]) * 100
        m["utility_" + z] = members[i]
    if sum(members) != m["net"]:
        raise ValueError("transfer counted twice")
    m["participant_loss"] = int(min(members) < 0)
    m["profit"] = m["operating"] - m["formation"]
    return m, events, cash


def forecasts_for(offers):
    return [list(o) for o in offers]
