"""ALink/24 safe-action calculator, Python path.

Three machine-checkable answers for one principal from one authenticated Market:
what is proved, what could still happen, what can be done next. Every bound is a
lower bound on remaining authority across all histories consistent with the
evidence. No input here can initiate a signature. Exact integers only.
"""

import json, sys

LIMIT = 1_000_000
SPONSOR = 3_000_000
OPEN = 2
BUSY = 3
JOBS = 96
FLOOR = 3_200_000
PROTECTED = 240_000
PRICE = (120_000, 450_000)
CEILING = 200_000
LOTS = 6
ZERO = "0" * 64


class Refusal(ValueError):
    pass


def check(ok, why="invalid evidence"):
    if not ok:
        raise Refusal(why)


def uint(v, top=2**64 - 1):
    check(type(v) is int and 0 <= v <= top, "integer")
    return v


def one(rows, key, value):
    found = [r for r in rows if r[key] == value]
    check(len(found) == 1, "missing or ambiguous " + key)
    return found[0]


def live(p):
    return p["joined"] and not p["retired"] and not p["recovering"]


def held(rows):
    # An exclusive first-cut right is consumed unless the order was refunded undelivered.
    return sorted({j["lot"] for j in rows if j["stage"] == 1 and (j["state"] != 5 or j["review"] != 0)})


def grant_state(g, person, time):
    if g["revoked"]:
        return "revoked"
    if not g["accepted"]:
        return "unaccepted"
    if g["generation"] != person["generation"]:
        return "prior-generation"
    if time is not None and g["until"] <= time:
        return "expired"
    if not live(person):
        return "principal-inactive"
    return "live"


def proved(m, root):
    check(len(m["jobs"]) == len(m["covers"]), "cover rows")
    p = one(m["people"], "id", root)
    rows = []
    for j, c in zip(m["jobs"], m["covers"]):
        if j["root"] != root:
            continue
        check((j["state"] < 4) == (c["closed"] == 0), "closure flag")
        rows.append(
            dict(
                job=j["id"],
                worker=j["worker"],
                supplier=j["supplier"],
                lot=j["lot"],
                stage=j["stage"],
                state=j["state"],
                price=j["price"],
                coverage=c["ceiling"],
                exposure=j["price"] + c["ceiling"],
                locked=(j["price"] + c["ceiling"]) if j["state"] < 4 else 0,
                review=j["review"],
                expires=j["expires"],
                winner=c["winner"],
            )
        )
    gross = sum(r["exposure"] for r in rows)
    check(p["gross"] >= gross and p["open"] == sum(r["state"] < 4 for r in rows), "row totals")
    return dict(
        principal=root,
        generation=p["generation"],
        controller=p["controller"],
        successor=p["successor"],
        live=live(p),
        gross=p["gross"],
        credit=p["credit"],
        open=p["open"],
        rows=rows,
        lotsHeld=held(rows),
        groupGross=sum(x["gross"] for x in m["people"]),
        reserve=m["reserve"],
        bonds=m["bonds"],
        protected=m["protected"],
        jobs=len(m["jobs"]),
        escrow=m["escrow"],
        contingent=m["contingent"],
    )


def hidden_for(m, person, time, charter, policy):
    """Bounded classes of operations an old signature could still cause for one principal."""
    out = []
    # The common mandate binds every hidden order too: nothing executes above the shared cap.
    left = min(max(0, LIMIT - person["gross"]), max(0, SPONSOR - sum(x["gross"] for x in m["people"])))
    for g in m["grants"]:
        if g["root"] != person["id"]:
            continue
        state = grant_state(g, person, time)
        room = min(max(0, g["limit"] - g["used"]), left, person["credit"])
        lots = list(range(LOTS))
        if policy and g["agent"] in policy.get("workers", {}):
            rule = policy["workers"][g["agent"]]
            room = min(room, uint(rule["maxExposure"]))
            lots = sorted(set(uint(x, LOTS - 1) for x in rule["lots"]))
        # A grant binds one supplier whose first-cut ask is fixed at join and whose offer
        # expires. A hidden order therefore costs at least that ask and at most the ask
        # plus the largest call ceiling, and cannot execute after the offer expires.
        seller = [x for x in m["people"] if x["id"] == g["supplier"]]
        ask = seller[0]["ask"] if len(seller) == 1 and seller[0]["role"] == 2 and live(seller[0]) and (time is None or seller[0]["expiry"] > time) else None
        if state == "live" and ask is None:
            state = "supplier-inactive"
        if state != "live" or room < max(PRICE[0], ask):
            out.append(dict(agent=g["agent"], supplier=g["supplier"], state=state, headroom=0, orders=0, slots=0, lots=[], until=g["until"]))
            continue
        orders = 1 if charter == "exit" else min(OPEN, room // ask)
        headroom = min(room, orders * (ask + CEILING))
        # Under the exit charter a worker with an open first cut can place a hidden one only
        # after that row closes, so the two never hold an open slot at the same time.
        slots = 0 if charter == "exit" and any(j["worker"] == g["agent"] and j["stage"] == 1 and j["state"] < 4 for j in m["jobs"]) else orders
        out.append(dict(agent=g["agent"], supplier=g["supplier"], state=state, headroom=headroom, orders=orders, slots=slots, lots=lots, until=g["until"]))
    return out


def possible(m, root, time=None, charter="exit", policy=None):
    p = one(m["people"], "id", root)
    if policy is not None:
        check(policy.get("principal") == root and policy.get("pin") == m["pin"], "policy binding")
    mine = hidden_for(m, p, time, charter, policy)
    root_hidden = min(sum(h["headroom"] for h in mine), max(0, LIMIT - p["gross"]), p["credit"])
    others = 0
    for q in m["people"]:
        if q["id"] == root:
            continue
        others += min(sum(h["headroom"] for h in hidden_for(m, q, time, charter, None)), max(0, LIMIT - q["gross"]), q["credit"])
    group_hidden = min(others, max(0, SPONSOR - p["gross"] - (sum(x["gross"] for x in m["people"]) - p["gross"])))
    lots = sorted({lot for h in mine for lot in h["lots"]})
    suppliers = {}
    for h in mine:
        if h["orders"]:
            suppliers[h["supplier"]] = suppliers.get(h["supplier"], 0) + h["orders"]
    barrier = [h["until"] for h in mine if h["state"] == "live"]
    return dict(
        grants=mine,
        rootHidden=root_hidden,
        groupHidden=group_hidden,
        openHidden=min(max(0, OPEN - p["open"]), sum(h["slots"] for h in mine)),
        lotsHidden=lots,
        suppliersHidden=suppliers,
        barrier=max(barrier) if barrier else None,
        lateSubmission=bool(barrier),
    )


def decide(m, root, proposal, time=None, charter="exit", policy=None):
    """A proposed first cut is safe only if every invariant survives every history."""
    p = one(m["people"], "id", root)
    facts = proved(m, root)
    could = possible(m, root, time, charter, policy)
    price, ceiling, lot = uint(proposal["price"]), uint(proposal["ceiling"]), uint(proposal["lot"])
    exposure = price + ceiling
    root_remaining = LIMIT - p["gross"] - could["rootHidden"]
    group_remaining = SPONSOR - facts["groupGross"] - could["rootHidden"] - could["groupHidden"]
    credit_remaining = p["credit"] - could["rootHidden"]
    bounds = dict(
        exposure=exposure,
        rootRemaining=root_remaining,
        groupRemaining=group_remaining,
        creditRemaining=credit_remaining,
        openFree=OPEN - p["open"] - could["openHidden"],
        lotsFree=[x for x in range(LOTS) if x not in facts["lotsHeld"] and x not in could["lotsHidden"]],
    )

    def refuse(reason, fact):
        return dict(allow=False, reason=reason, missingFact=fact, bounds=bounds, proved=facts, possible=could)

    try:
        check(facts["live"] and p["role"] == 1, "principal is not an active customer")
        check(PRICE[0] <= price <= PRICE[1] and ceiling <= CEILING, "price or ceiling outside charter")
        s = one(m["people"], "id", proposal["supplier"])
        check(live(s) and s["role"] == 2, "supplier inactive")
        check(s["ask"] == price, "price is not the supplier's current ask")
        check(time is None or s["expiry"] > time, "supplier offer expired")
        if ceiling:
            b = one(m["bids"], "keeper", proposal["preferred"])
            check(b["price"] == ceiling and (time is None or b["until"] > time), "keeper quote mismatch or expired")
        check(lot < LOTS, "lot outside charter")
    except Refusal as e:
        return refuse(str(e), "quote eligibility")
    if lot in facts["lotsHeld"]:
        return refuse("exclusive right already consumed for this lot", "a proved row holds lot " + str(lot))
    if lot in could["lotsHidden"]:
        return refuse("lot possibly reserved by an unresolved authorization", "revocation, expiry past " + str(could["barrier"]) + " or a proved booking for the hidden order")
    if bounds["openFree"] < 1:
        return refuse("an open purchase slot may still be consumed", "proof that hidden orders cannot execute")
    busy = sum(j["supplier"] == proposal["supplier"] and j["state"] < 4 for j in m["jobs"]) + could["suppliersHidden"].get(proposal["supplier"], 0)
    if busy + 1 > BUSY:
        return refuse("supplier capacity may be consumed by hidden orders", "supplier capacity proof")
    if exposure > root_remaining:
        return refuse("exposure exceeds the lifetime gross lower bound", "a proved outcome for the hidden authorization worth " + str(could["rootHidden"]))
    if exposure > group_remaining:
        return refuse("exposure exceeds the common mandate lower bound", "group headroom proof")
    if exposure > credit_remaining:
        return refuse("exposure exceeds liquid credit after hidden debits", "credit proof")
    if facts["jobs"] + 1 + could["openHidden"] > JOBS:
        return refuse("job table may fill", "capacity proof")
    if facts["reserve"] < FLOOR + price // 8 or facts["protected"] != PROTECTED:
        return refuse("office reserve or protected amount outside charter", "reserve proof")
    return dict(
        allow=True,
        reason="every invariant holds in every admissible history",
        enforcement="institution::lot::book at execution, chain 4",
        bounds=bounds,
        proved=facts,
        possible=could,
        expiryBound=min([s["expiry"]] + ([one(m["bids"], "keeper", proposal["preferred"])["until"]] if ceiling else [])),
    )


def actions(m, root, time=None, charter="exit", policy=None):
    """Permissible next actions with their resource bounds, evidence dependencies and expiry."""
    facts = proved(m, root)
    could = possible(m, root, time, charter, policy)
    out = []
    for r in facts["rows"]:
        if r["state"] == 2:
            out.append(dict(action="consume-or-hold", job=r["job"], bound=r["price"], enforcement="controller signature", expiry=r["review"]))
        if r["state"] == 1:
            out.append(dict(action="await-delivery", job=r["job"], bound=r["exposure"], expiry=r["expires"], remedy="refund after expiry"))
        if r["state"] == 3:
            out.append(dict(action="resolve", job=r["job"], bound=r["coverage"], enforcement="anyone"))
    for h in could["grants"]:
        if h["state"] == "live":
            out.append(dict(action="revoke-worker", worker=h["agent"], removes=h["headroom"], enforcement="controller signature", alternative="wait until " + str(h["until"])))
    best = LIMIT - facts["gross"] - could["rootHidden"]
    for s in m["people"]:
        if s["role"] == 2 and live(s) and (time is None or s["expiry"] > time):
            for lot in range(LOTS):
                d = decide(m, root, dict(price=s["ask"], ceiling=0, lot=lot, supplier=s["id"], preferred=ZERO), time, charter, policy)
                if d["allow"]:
                    out.append(dict(action="order", supplier=s["id"], lot=lot, price=s["ask"], bound=best, expiry=s["expiry"], enforcement=d["enforcement"]))
    if could["barrier"]:
        out.append(dict(action="wait", until=could["barrier"], unlocks=could["rootHidden"], evidence="authenticated ledger time past the last live grant"))
    return dict(proved=facts, possible=could, actions=out)


if __name__ == "__main__":
    q = json.loads(sys.stdin.read(4 * 1024 * 1024))
    op = q.get("op", "decide")
    args = (q["market"], q["root"])
    kw = dict(time=q.get("time"), charter=q.get("charter", "exit"), policy=q.get("policy"))
    try:
        if op == "decide":
            out = decide(*args, q["proposal"], **kw)
        elif op == "actions":
            out = actions(*args, **kw)
        elif op == "possible":
            out = possible(*args, **kw)
        else:
            out = proved(*args)
    except Refusal as e:
        out = dict(allow=False, quarantine=True, reason=str(e))
    print(json.dumps(out, sort_keys=True, separators=(",", ":")))
