"""Whole-history VIII simulation. Cash, transfers, utility and exposures are distinct."""

from random import Random
from typing import NamedTuple
from science_cash import INITIAL
from science_plan import Risk, Outcome, CELLS, admission, propose, validate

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
)


class Offer(NamedTuple):
    t: int
    price: int
    fee: int
    gross: int
    local: int
    warnings: tuple


class Release(NamedTuple):
    available: tuple
    consent: int
    late: int
    delay: int


def market(case, seed):
    rng = Random(seed)
    n = {"brief": 3, "long": 16}.get(case, 11)
    rate = {"search": 196, "frictionless": 9, "competition": 92}.get(case, 75)
    fixed = 2300 if case == "overhead" else 250
    profile = rng.choice([0, 1])
    pp = 10 if case == "thin" else rng.choice([11, 12, 13])
    fee = 7 if case == "thin" else 6
    risk = 0.19 if case == "outages" else 0.05
    days = []
    for i in range(n):
        if case == "irregular" and i and rng.random() < 0.43:
            continue
        baseline = [0.91, 0.54]
        if case == "decline":
            baseline[0] -= 0.7 * i / n
        if profile ^ (case == "reversal" and i >= n // 2):
            baseline.reverse()
        down = rng.random() < (0.31 if case == "outages" else 0.04)
        available = tuple(int(rng.random() < v and not down) for v in baseline)
        warning = tuple(int(x ^ (rng.random() < 0.27)) for x in available)
        delay = (
            5
            if case == "shock" and i in (1, 2, 3, 4)
            else rng.choice([1, 3, 5]) if case == "late" else rng.choice([1, 1, 1, 2])
        )
        value = 100 * rng.randint(15, 26)
        cheap = rng.random() < 0.36
        local = rng.randint(650, 900) if cheap else rng.randint(1000, 1910)
        payment = pp
        # Both competing pools post prices in the competition environment.
        if case == "competition":
            payment = min(pp, rng.randint(10, 14))
        days.append(
            (
                Offer(i, payment, fee, value, local, warning),
                Release(
                    available, int(rng.random() < 0.86), int(rng.random() < 0.06), delay
                ),
            )
        )
    forecast = round(0.58 * n) if case == "irregular" else n
    return (forecast, pp, fee, rate, fixed, risk), days


class Ledger:
    def __init__(self):
        self.cash = list(INITIAL) + [0]
        self.held = 0
        self.exposure = 0
        self.low = 16
        self.high = 0
        self.peak = 16
        self.drawdown = 0
        self.tape = []

    def record(self, t, event, i=-1, p=0, f=0, s=0):
        if min(self.cash) < 0 or self.held < 0 or sum(self.cash) + self.held != 300:
            raise ValueError("cash conservation")
        self.tape.append((t, event, i, p, f, s, *self.cash, self.held))
        if event != "close":
            self.low = min(self.low, self.cash[7])
            self.peak = max(self.peak, self.cash[7])
            self.drawdown = max(self.drawdown, self.peak - self.cash[7])
        self.high = max(self.high, self.held)

    def open(self, stand):
        b = self.cash
        b[7] = 16
        if stand:
            b[1] -= 8
            b[5] -= 4
            b[6] -= 4
        else:
            # An independent broker earmarks the identical amount, no pool.
            b[1] -= 16
        self.record(-1, "pool" if stand else "earmark")

    def close(self, t, stand):
        b = self.cash
        amount = b[7]
        part = amount // 4 if stand else 0
        b[5] += part
        b[6] += part
        b[1] += amount - 2 * part
        b[7] = 0
        self.record(t, "close")

    def reserve(self, t, p, f):
        b = self.cash
        b[0] -= p
        b[2] -= 2
        b[4] += 1
        b[7] -= f + 3
        self.held += p + f + 4
        self.exposure += f + 2
        self.record(t, "reserve", t, p, f, 2)

    def swap(self, t):
        self.cash[2] += 2
        self.cash[3] -= 2
        self.record(t, "swap", t, 0, 0, 3)

    def release(self, t, i, p, f, s, ok):
        b = self.cash
        b[s] += 2
        if ok:
            b[s] += f
            b[7] += p
            b[5] += 1
            b[6] += 1
        else:
            b[0] += p
            b[7] += f + 2
        self.held -= p + f + 4
        self.exposure -= f + 2
        self.record(t, "settle" if ok else "cancel", i, p, f, s)


def run(arm, mkt, detail=False):
    spec, days = mkt
    count = len(days)
    requested, warning, exchange, learn = CELLS[arm]
    strategies = (
        {k: admission(*spec, k) for k in ("cheap", "expected", "robust")}
        if detail
        else {}
    )
    _, team = (
        strategies.get("robust") or admission(*spec, "robust")
        if requested
        else ((), None)
    )
    stand = int(bool(team))
    direct = arm in ("A", "B")
    rules = arm == "rules"
    rate = 0 if direct else 16 if stand else spec[3]
    startup = team["obligation"] - 80 - 8 * spec[0] if stand else 18 if requested else 0
    ending = 80 * stand
    ledger = Ledger()
    cash = ledger.cash
    if arm != "A":
        ledger.open(stand)
    pending = []
    history = []
    facts = []
    proposals = []
    risk = Risk()
    expenses = [0] * 7
    metrics = dict.fromkeys(
        (
            "on",
            "delivered",
            "gross",
            "compute",
            "waste",
            "negotiation",
            "coordination",
            "finance",
            "replacement",
            "recovery",
            "recovery_ticks",
            "capital_seconds",
            "settlement",
            "exercises",
            "transfer",
            "requests",
            "blocked",
            "local",
            "accepted",
            "revenue",
            "refused",
            "lost",
            "C",
            "D",
            "forecast_sq",
            "labels",
            "duration",
            "funds_committed",
        ),
        0,
    )
    metrics.update(formed=stand, formation=startup, closure=ending)
    m = metrics
    expenses[1] = startup + ending

    def drain(t):
        nonlocal pending
        left = []
        for due, i, p, f, s in pending:
            if due > t:
                left.append((due, i, p, f, s))
                continue
            ledger.release(due, i, p, f, s, True)
            m["revenue"] += p
            if detail:
                facts.append(
                    dict(kind="settled", order=i, t=due, revenue=p, profit=p - f - 3)
                )
        pending = left

    for j, (offer, hidden) in enumerate(days):
        t, p, f, v, local, advisory = offer
        drain(t)
        if j == count // 2 and arm != "A":
            # A new planner rebuilds exclusively from prior validated outcomes.
            risk = Risk()
            if arm != "fresh":
                for outcome in history:
                    risk.ingest(outcome)
            else:
                history = []
            m["replacement"] += 14
            expenses[1] += 14
        projection = risk.predict(advisory if warning else (), learn)
        exchangeable = bool(exchange and not any(x[4] == 3 for x in pending))
        initial = propose(t, projection, f, v, exchangeable, rules)
        validate(initial, t, f, v, exchangeable)
        can = (
            cash[0] >= p
            and cash[7] >= f + 7
            and len(pending) < 2
            and cash[2] >= 2
            and not any(x[4] == 2 for x in pending)
            and cash[7] + ledger.exposure - 1 >= 10
        )
        if detail:
            proposals.append(
                dict(
                    request=offer,
                    forecast=initial,
                    immediate=cash[7],
                    liquid=can,
                    exchangeable=exchangeable,
                )
            )
        # Direct local alternative consumes no ledger funds. B can choose either.
        local_surplus = max(0, v - local)
        if (
            arm == "A"
            or arm == "B"
            and (not can or local_surplus >= initial.benefit - 520)
        ):
            if local_surplus:
                m["local"] += 1
                m["delivered"] += 1
                m["on"] += 1
                m["gross"] += v
                m["compute"] += local
                expenses[0] += local
            else:
                m["refused"] += 1
            continue
        m["requests"] += 1
        m["negotiation"] += rate
        expenses[1] += rate
        coord = 6 if direct else 8 if stand else 12
        m["coordination"] += coord
        expenses[1] += coord
        if not can:
            m["blocked"] += 1
            continue
        if initial.benefit < 520 or p - f - 2 < 1:
            m["refused"] += 1
            continue
        # Commit before discovering consent or reading service outcomes.
        ledger.reserve(t, p, f)
        m["accepted"] += 1
        expenses[4] += 12
        m["coordination"] += 12
        supplier = 2
        changed = 0
        if initial.action == "transfer":
            cost = 28
            if hidden.consent and cash[3] >= 2:
                supplier = 3
                changed = 1
                m["transfer"] += 1
                ledger.swap(t)
            else:
                cost += 12
                m["lost"] += 1
            m["recovery"] += cost
            expenses[1] += cost
            m["recovery_ticks"] += 1
        m["CD"[supplier - 2]] += 1
        ok = hidden.available[supplier - 2]
        outcome = Outcome(t, supplier, ok)
        risk.ingest(outcome)
        history.append(outcome)
        m["forecast_sq"] += round((projection[supplier - 2] - ok) ** 2 * 10000)
        m["labels"] += 1
        m["exercises"] += ok
        delay = hidden.delay if ok else 1
        # A one-tick execution fee is financed even if cancelled during the tick.
        hold = (p + f + 4) * delay
        m["capital_seconds"] += hold
        m["funds_committed"] += p + f + 4
        m["finance"] += hold
        expenses[1] += hold
        settle = 5 if direct else 57 if arm == "priced" else 18
        expenses[1] += settle
        m["settlement"] += settle
        if not ok:
            ledger.release(t, t, p, f, supplier, False)
            expenses[1] += 60
            m["waste"] += 60
        else:
            m["on"] += 1 - hidden.late
            m["delivered"] += 1
            m["gross"] += v // 2 if hidden.late else v
            m["compute"] += 520
            expenses[supplier] += 400
            expenses[5] += 60
            expenses[6] += 60
            pending.append((t + delay, t, p, f, supplier))
            pending.sort()
        if detail:
            facts.append(
                dict(
                    kind="verified",
                    order=t,
                    quote=[p, f],
                    provider=supplier,
                    ready=ok,
                    quote_accepted=True,
                    attempted=initial.action == "transfer",
                    exchange=changed,
                    customer_accept=bool(ok),
                    late=bool(ok and hidden.late),
                    forecast_absolute_error=abs(projection[supplier - 2] - ok),
                    delay=delay,
                    recovery_cost=cost if initial.action == "transfer" else 0,
                    negotiation_cost=rate,
                    verified_quality=int(ok),
                    actual_cost=hold,
                )
            )
    end = max([days[-1][0].t + 1] + [x[0] for x in pending])
    drain(end)
    if arm != "A":
        m["operating"] = cash[7] - 16
        ledger.close(end, stand)
    else:
        m["operating"] = 0
    # No uncovered debt is possible here. This is not an insolvency stress test.
    if pending or ledger.held:
        raise ValueError("unreleased cash")
    m.update(
        max_locked=ledger.high,
        drawdown=ledger.drawdown,
        insolvent=0,
        duration=stand * end,
        declined=int(requested and not stand),
        demands=count,
    )
    utility = [(cash[k] - INITIAL[k]) * 100 - expenses[k] for k in range(7)]
    utility[0] += m["gross"]
    for ix, key in enumerate("ABCDEFG"):
        m["utility_" + key] = utility[ix]
    m["net"] = sum(utility)
    m["negative_member"] = int(bool(stand and min(utility[k] for k in (1, 5, 6)) < 0))
    if m["net"] != m["gross"] - sum(
        m[k]
        for k in (
            "compute",
            "waste",
            "coordination",
            "negotiation",
            "finance",
            "replacement",
            "recovery",
            "settlement",
            "formation",
            "closure",
        )
    ):
        raise ValueError("internal transfer leaked")
    if detail:
        return (
            m,
            ledger.tape,
            dict(facts=facts, proposals=proposals, strategies=strategies, metrics=m),
        )
    return m, ledger.tape, None


def upper(mkt):
    # Relax the cash, authorization, delay and expense constraints.
    out = dict.fromkeys(run("A", mkt)[0], 0)
    for offer, release in mkt[1]:
        gross = offer.gross
        local = max(0, gross - offer.local)
        partner = (
            max(0, (gross // 2 if release.late else gross) - 520)
            if any(release.available)
            else 0
        )
        out["net"] += max(local, partner)
        out["gross"] += (
            (gross // 2 if release.late else gross)
            if partner > local
            else gross if local else 0
        )
        out["delivered"] += int(max(local, partner) > 0)
        out["on"] += int(
            max(local, partner) > 0 and not (partner > local and release.late)
        )
        out["demands"] += 1
    out["compute"] = out["gross"] - out["net"]
    return out
