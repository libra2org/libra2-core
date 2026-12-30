"""Independent executable accounting rules for the XX laboratory.

No RPC or wallet dependency. Decode the exact Market BCS layout, reconstruct
each transition from the authorized call, and compare the entire result.
The two absolute deadlines originate from certified state, not a local clock.
"""

from collections import Counter
import copy
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stranger"))
from portable import Reader, ok

SUPPLY = 100_000_000_000
ZERO = "0" * 64


def decode(blob):
    r = Reader(bytes.fromhex(blob))

    def address():
        return r.h().hex()

    def word():
        r.literal(b"\x20")
        return address()

    def vector(key, cap, fields):
        n = r.tag()
        ok(n <= cap)
        table = {}
        for _ in range(n):
            ident = key()
            ok(ident not in table)
            table[ident] = {k: read() for k, read in fields.items()}
        return table

    flag = lambda: bool(r.opt())
    out = dict(pin=word(), registry=address(), steward=address())
    out["people"] = vector(
        address,
        12,
        dict(
            controller=address,
            successor=address,
            approved=flag,
            joined=flag,
            recovering=flag,
            retired=flag,
            generation=r.u,
            credit=r.u,
            gross=r.u,
            open=r.u,
        ),
    )
    out["grants"] = vector(
        address,
        72,
        dict(
            root=address,
            supplier=address,
            generation=r.u,
            limit=r.u,
            used=r.u,
            until=r.u,
            revoked=flag,
        ),
    )
    out["jobs"] = vector(
        word,
        96,
        dict(
            root=address,
            worker=address,
            supplier=address,
            generation=r.u,
            price=r.u,
            a=r.u,
            b=r.u,
            expires=r.u,
            review=r.u,
            result=r.u,
            state=r.u,
        ),
    )
    for key in ("vault", "reserve", "bonds", "protected", "escrow", "fees"):
        out[key] = r.u()
    ok(r.pos == len(r.b), "trailing bytes")
    return out


def live(x):
    return x["joined"] and not x["recovering"] and not x["retired"]


def invariants(m):
    people, grants, jobs = m["people"], m["grants"], m["jobs"]
    keys = [ZERO, m["registry"], m["steward"], *people, *grants]
    for root, p in people.items():
        if p["joined"]:
            keys.append(p["successor"])
        ok(p["controller"] == (root if p["generation"] == 1 else p["successor"]))
        own = [j for j in jobs.values() if j["root"] == root]
        ok(p["gross"] == sum(j["price"] for j in own) <= 1_000_000, "principal ceiling")
        ok(p["open"] == sum(j["state"] < 4 for j in own) <= 2, "concurrency")
        ok(p["credit"] >= 0 and sum(g["root"] == root for g in grants.values()) <= 6)
        ok(sum(j["supplier"] == root and j["state"] < 4 for j in jobs.values()) <= 3)
    ok(len(keys) == len(set(keys)), "conflicting roles")
    for worker, g in grants.items():
        ok(g["root"] != g["supplier"] and 0 < g["limit"] <= 1_000_000)
        orders = [j for j in jobs.values() if j["worker"] == worker]
        ok(g["used"] == sum(j["price"] for j in orders) <= g["limit"])
        ok(
            all(
                j[k] == g[k] for j in orders for k in ("root", "supplier", "generation")
            )
        )
    held = [j["price"] for j in jobs.values() if j["state"] < 4]
    ok(m["escrow"] == sum(held) and m["bonds"] == sum(n // 8 for n in held))
    ok(m["vault"] == sum(p["credit"] for p in people.values()) + sum(held))
    ok(m["reserve"] + m["bonds"] == 4000000 and m["reserve"] >= 3200000)
    ok(
        m["protected"] == 240000
        and m["fees"] == 40000 * sum(j["state"] == 4 for j in jobs.values())
    )


def apply(previous, call, actor, cash, anchor, actual):
    """Evaluate a successful request, mutating only the replay's cash accounts."""
    op, args = call["fn"], call["args"]
    if op == "form":
        ok(previous is None and actor == anchor["addresses"]["publisher"])
        cash[actor] -= 4240000
        return dict(
            pin=anchor["pin"],
            registry=args[0],
            steward=args[1],
            people={},
            grants={},
            jobs={},
            vault=0,
            reserve=4000000,
            bonds=0,
            protected=240000,
            escrow=0,
            fees=0,
        )
    m = copy.deepcopy(previous)
    people, grants, jobs = m["people"], m["grants"], m["jobs"]
    key = args[0]
    if op == "permit":
        if actor == m["registry"]:
            ok(key not in people)
            people[key] = dict(
                controller=key,
                successor=ZERO,
                approved=False,
                joined=False,
                recovering=False,
                retired=False,
                generation=1,
                credit=0,
                gross=0,
                open=0,
            )
        else:
            ok(actor == m["steward"] and not people[key]["approved"])
            people[key]["approved"] = True
    elif op == "join":
        p = people[actor]
        ok(p["approved"] and not p["joined"] and args[1] <= 12000000)
        p.update(joined=True, successor=key, credit=args[1])
        cash[actor] -= args[1]
        m["vault"] += args[1]
    elif op == "rotate":
        p = people[key]
        ok(p["joined"] and p["generation"] == 1)
        if p["recovering"]:
            ok(actor == m["steward"])
            p.update(generation=2, controller=p["successor"], recovering=False)
        else:
            ok(actor == p["successor"])
            p["recovering"] = True
    elif op in ("grant", "leave", "withdraw", "suspend"):
        p = people[grants[key]["root"] if op == "suspend" else key]
        ok(actor == p["controller"] and p["joined"] and not p["recovering"])
        if op == "suspend":
            ok(not grants[key]["revoked"])
            grants[key]["revoked"] = True
        elif op == "withdraw":
            ok(0 < args[1] <= p["credit"])
            p["credit"] -= args[1]
            cash[actor] += args[1]
            m["vault"] -= args[1]
        elif op == "leave":
            ok(live(p))
            p["retired"] = True
        else:
            _, worker, supplier, cap, deadline = args
            ok(live(p) and live(people[supplier]) and worker not in grants)
            grants[worker] = dict(
                root=key,
                supplier=supplier,
                generation=p["generation"],
                limit=cap,
                used=0,
                until=deadline,
                revoked=False,
            )
    elif op == "order":
        _, seller, n, a, b = args
        g = grants[actor]
        root = g["root"]
        p = people[root]
        ok(
            live(p)
            and live(people[seller])
            and not g["revoked"]
            and g["supplier"] == seller
        )
        ok(g["generation"] == p["generation"] and key not in jobs)
        ok(120000 <= n <= 450000 and 10 <= a <= 89 and 10 <= b <= 89)
        due = actual["jobs"][key]["expires"]
        ok(0 < due - 90 < g["until"] <= due - 90 + 3600)
        jobs[key] = dict(
            root=root,
            worker=actor,
            supplier=seller,
            generation=p["generation"],
            price=n,
            a=a,
            b=b,
            expires=due,
            review=0,
            result=0,
            state=1,
        )
        p["gross"] += n
        p["credit"] -= n
        p["open"] += 1
        g["used"] += n
        m["escrow"] += n
        m["reserve"] -= n // 8
        m["bonds"] += n // 8
    else:
        j = jobs[key]
        s = people[j["supplier"]]
        p = people[j["root"]]
        if op in ("consume", "hold"):
            ok(actor == p["controller"] and not p["recovering"] and j["state"] == 2)
        if op == "deliver":
            ok(actor == s["controller"] and not s["recovering"] and j["state"] == 1)
            review = actual["jobs"][key]["review"]
            ok(args[1] in (1, 2) and j["expires"] - 90 <= review - 30 <= j["expires"])
            j.update(result=args[1], review=review, state=2)
        elif op == "hold":
            j["state"] = 3
        else:
            ok(j["state"] in {"resolve": (2, 3), "refund": (1,), "consume": (2,)}[op])
            pay = j["result"] == (1 if j["a"] + j["b"] <= 98 else 2)
            ok(pay or op != "consume")
            n = j["price"]
            m["reserve"] += n // 8
            m["bonds"] -= n // 8
            m["escrow"] -= n
            p["open"] -= 1
            if pay:
                j["state"] = 4
                s["credit"] += n - 40000
                m["vault"] -= 40000
                m["fees"] += 40000
                cash[m["registry"]] += 30000
                cash[m["steward"]] += 10000
            else:
                j["state"] = 5
                p["credit"] += n
    return m
