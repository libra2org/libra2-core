"""Second ledger implementation. Project account totals from completed service counts."""

import hashlib
import json
from science_cash import INITIAL, trace
from science_plan import Outcome, Risk, validate


def require(ok):
    if not ok:
        raise ValueError("replay invariant")


def audit(tape, m, mkt):
    if not tape:
        require(not m["accepted"] and not m["formed"])
        return 0
    offers = {x.t: (x, y) for x, y in mkt[1]}
    pool = tape[0][1] == "pool"
    require(tape[0][1] in ("pool", "earmark") and pool == m["formed"])
    live = {}
    done = set()
    paid = [0, 0]
    n = nr = earned = hits = 0
    last = -1
    for index, row in enumerate(tape):
        t, op, i, p, f, s, *book = row
        require(last <= t)
        last = t
        if not index:
            require(t == -1)
        elif op == "reserve":
            quote, release = offers[t]
            require((i, p, f, s) == (t, quote.price, quote.fee, 2))
            require(
                i not in done
                and i not in live
                and len(live) < 2
                and all(k[2] != 2 for k in live.values())
            )
            require(10 <= p <= 18 and 6 <= f <= 10 and min(book) >= 0)
            require(book[7] >= 4 and 16 + earned - nr - 1 >= 10)
            nr += 1
            live[i] = (p, f, s)
        elif op == "swap":
            quote, release = offers[i]
            require(
                t == i
                and release.consent
                and s == 3
                and live[i][2] == 2
                and all(k[2] != 3 for k in live.values())
            )
            live[i] = (*live[i][:2], 3)
        elif op in ("cancel", "settle"):
            require((p, f, s) == live.pop(i))
            done.add(i)
            release = offers[i][1]
            require(release.available[s - 2] == int(op == "settle"))
            if op == "settle":
                require(t == i + release.delay)
                hits += 1
                paid[s - 2] += f
                earned += p - f - 2
                n += p
            else:
                require(t == i)
        else:
            require(op == "close" and not live and index == len(tape) - 1)
        customer = sum(x[0] for x in live.values())
        payroll = sum(x[1] + 2 for x in live.values())
        locked = customer + payroll + 2 * len(live)
        bond = [2 * sum(x[2] == s for x in live.values()) for s in (2, 3)]
        residual = 16 + earned - nr - payroll
        equity = (residual // 4 if pool else 0) if op == "close" else 0
        broker = (
            40 - (8 if pool else 16) + (residual - 2 * equity if op == "close" else 0)
        )
        qa = 20 - 4 * int(pool) + hits + equity
        expected = [
            180 - n - customer,
            broker,
            15 + paid[0] - bond[0],
            15 + paid[1] - bond[1],
            10 + nr,
            qa,
            qa,
            0 if op == "close" else residual,
            locked,
        ]
        require(expected == book and sum(book) == 300 and min(book) >= 0)
    require(
        op == "close"
        and n == m["revenue"]
        and nr == m["accepted"]
        and hits + m["local"] == m["delivered"]
    )
    require(m["operating"] == earned - nr)
    return len(tape)


def memory(detail, mkt, arm):
    """Trusted replay enters observations. Discard predictions as training labels."""
    from science_plan import CELLS

    _, advisory, exchange, learning = CELLS[arm]
    accepted = {x["order"]: x for x in detail["facts"] if x["kind"] == "verified"}
    book = Risk()
    facts = []
    for index, ((offer, release), proposal) in enumerate(
        zip(mkt[1], detail["proposals"], strict=True)
    ):
        if arm == "fresh" and index == len(mkt[1]) // 2:
            book = Risk()
        fore = proposal["forecast"]
        i = offer.t
        require(
            fore.probability
            == book.predict(offer.warnings if advisory else (), learning)
        )
        validate(fore, i, offer.fee, offer.gross, proposal["exchangeable"])
        if i in accepted:
            item = accepted[i]
            s = item["provider"]
            require(s == 2 + int(fore.action == "transfer" and release.consent))
            require(item["ready"] == release.available[s - 2])
            observed = Outcome(i, s, item["ready"])
            book.ingest(observed)
            facts.append(observed)
    return facts


def append(history, observation, attested, target=None):
    """Only a released evidence object can enter this bounded view.

    attested is supplied by the trusted independent replay, never by a proposal.
    A correction supersedes only an earlier label for this exact order and role.
    """
    require(type(observation) == Outcome and type(attested) == Outcome)
    Risk().ingest(observation)
    require(observation == attested and len(history) < 32)
    view = projection(history)
    if target is None:
        require(all(obs.revision < observation.revision for obs in view))
    else:
        require(type(target) == int and 0 <= target < len(view))
        require(observation[:2] == view[target][:2] and observation != view[target])
    record = [len(history), target, observation, history[-1][-1] if history else ""]
    digest = hashlib.sha256(json.dumps(record).encode()).hexdigest()
    return history + [record + [digest]]


def projection(history):
    state = []
    prev = ""
    for i, entry in enumerate(history):
        require(entry[0] == i and entry[-2] == prev)
        prev = hashlib.sha256(json.dumps(entry[:-1]).encode()).hexdigest()
        require(prev == entry[-1])
        obs = Outcome(*entry[2])
        Risk().ingest(obs)
        if entry[1] is None:
            state.append(obs)
        else:
            state[entry[1]] = obs
    return state
