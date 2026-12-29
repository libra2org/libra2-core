"""A planner sees current offers and previous authenticated orders only."""

import goods


def vote(b, member, overhead):
    # trailing customer arrivals, with a haircut and finite capacity
    recent = [j for j in b["jobs"] if j["phase"] == "paid"][-6:]
    paired = sum(t["terms"][7] == 5 for t in recent)
    units = min(6, paired)
    carrying = 0.2 if member == "owner2" else 0.15
    # Maker forgoes one unit per order but avoids setup and search costs.
    saved = units * (1.3 if member == "owner2" else 1 / 3)
    cost = overhead + carrying + (units if member == "owner2" else 0)
    return dict(
        role=member,
        revision=b["rev"],
        sample=len(recent),
        compatible=paired,
        forecast=units,
        expected=saved,
        cost=cost,
        capital=2,
        exit="residual only",
        action=(
            ("continue" if b["org"] else "form")
            if saved > cost
            else ("wind" if b["org"] else "refuse")
        ),
    )


def decide(b, offer):
    rows = offer["rows"]
    n = len(rows)
    ids = [r[0] for r in rows]
    for j in b["jobs"]:
        if j["terms"][0] in ids:
            return dict(action="hold", revision=b["rev"], obligation=j)
    compatible = False
    try:
        compatible = n == 2 and goods.plan(rows)["sheets"] == 1 and offer["share"]
    except ValueError:
        pass
    options = {}
    for name, price, search, coord, settlement, capital, loss, delay, eligible in [
        ("local", offer["local"], 0, 0, 0, 0, 0, 0, offer["capable"]),
        ("spot", 9, 0.8, 0.4, 0.2, 0.1, 0.3, 1, n == 1 and not offer["partner"]),
        ("exchange", 10, 0.9, 0.5, 0.2, 0.1, 0.3, 1, n == 1 and offer["partner"]),
        ("pool", 5, 1, 0.6, 0.2, 0.1, 0.4, 1, compatible),
        (
            "enterprise",
            5,
            0.1,
            0.1,
            0.2,
            0.1,
            0.3,
            1,
            compatible and b["phase"] == "ACTIVE",
        ),
        (
            "form",
            5,
            0.1,
            0.1 + offer["overhead"] / max(1, min(6, len(b["jobs"]))),
            0.2,
            0.2,
            0.3,
            1,
            compatible
            and b["phase"] == "OPEN"
            and all(
                vote(b, m, offer["overhead"])["action"] == "form"
                for m in ("owner2", "issuer", "clock")
            ),
        ),
        (
            "wait",
            0,
            0,
            0,
            0,
            0,
            0,
            1,
            offer["wait_value"] > 0 and min(t[5] for t in rows) > 3,
        ),
        ("decline", 0, 0, 0, 0, 0, 0, 0, True),
    ]:
        val = (
            0
            if name == "decline"
            else offer["wait_value"] if name == "wait" else offer["value"]
        )
        external = name not in ("local", "wait", "decline")
        allowed = eligible and (
            not external
            or (
                not b["paused"]
                and all(b["cash"][t[1]] >= price + 4 for t in rows)
                and b["escrow"] + n * price <= 40
            )
        )
        options[name] = dict(
            feasible=allowed,
            product=val,
            production=price,
            negotiation=search,
            coordination=coord,
            settlement=settlement,
            capital=capital,
            failure=loss,
            delay=delay,
            uncertainty=loss,
            net=round(val - price - search - coord - settlement - capital - loss, 4),
            permissions=(
                "customer, supplier, stock witnesses"
                + (", board" if name in ("form", "enterprise") else "")
                if external
                else "customer"
            ),
        )
    ranked = sorted(
        [k for k, v in options.items() if v["feasible"]],
        key=lambda k: options[k]["net"],
        reverse=True,
    )
    winner = ranked[0] if options[ranked[0]]["net"] > 0 else "decline"
    return dict(
        ids=ids,
        information=offer,
        revision=b["rev"],
        expiry=b["rev"] + 1,
        alternatives=options,
        action=winner,
        margin=(
            round(
                options[winner]["net"]
                - max(options[k]["net"] for k in ranked if k != winner),
                5,
            )
            if len(ranked) > 1
            else 0
        ),
    )
