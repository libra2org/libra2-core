"""Reconcile authenticated transaction exports against terms, work and journals."""

from collections import Counter, defaultdict
import math, sqlite3
from native import *
from link import verify, TOOLS, VerifyKey
from operators_xii import wire, GROUPS
from workshop import work


def check_order(o, pin, org, tx):
    log = o["conversation"]
    verify(log)
    grant = log["grant"]
    terms = o["terms"]
    need(terms["org"] == org and digest([pin, terms]) == o["id"], "identity")
    need(
        grant[:4] == ["0.4.0", pin, o["id"], terms["generation"]]
        and grant[7:] == [digest(terms), terms["quote"], o["artifact"]],
        "grant",
    )
    need(
        digest(o["bins"]) == o["artifact"] and work("check", dict(terms["task"], bins=o["bins"])),
        "work",
    )
    need(
        tx["sender"] == terms["buyer"][2:]
        and tx["hash"] == o["tx"]
        and tx["version"] == o["version"]
        and tx["success"]
        and tx["function"] == "pay",
        "sale",
    )
    need(log["steps"][-1][2:4] == [o["tx"][2:], o["version"]], "false receipt")
    need(
        o["amount"] == terms["quote"]
        and tx["args"]
        == [org[2:], "20" + o["id"], o["amount"].to_bytes(8, "little").hex(), "20" + o["artifact"]],
        "terms",
    )


def check_recovery(order, endpoint, sale, retry):
    # Both effects must come from the certified export. Routes are lab observations.
    need(
        retry is not None
        and not retry["success"]
        and retry["version"] > sale["version"]
        and retry["sequence"] == sale["sequence"] + 1
        and all(retry[k] == sale[k] for k in ("module", "function", "sender", "args")),
        "unproven duplicate rejection",
    )
    original = order["conversation"]["gateway"]
    need(
        order.get("recovered_by") == {"python": "rust", "rust": "python"}.get(original, original)
        and order.get("reader") == (endpoint + 1) % 5,
        "recovery route",
    )


def operators(rows, anchor):
    p = rows["packet"]
    need(
        p["seats"] == list(map(list, GROUPS))
        and p["threshold"] == 5
        and p["waypoint"] == anchor["waypoint"],
        "epoch anchor",
    )
    need(
        len(set(p["keys"].values())) == 7
        and len(rows["signatures"]) == len(rows["enrollments"]) == 4,
        "operator count",
    )
    seen = set()
    for group, (rec, sig) in zip(GROUPS, rows["enrollments"]):
        key = VerifyKey(bytes.fromhex(rec["id"]))
        key.verify(wire(rec), bytes.fromhex(sig))
        key.verify(wire(p), bytes.fromhex(rows["signatures"][rec["id"]]))
        need(rec["keys"] == {str(i): p["keys"][str(i)] for i in group}, "seat substitution")
        seen.add(rec["id"])
    need(len(seen) == 4, "overlap")


def fairness(native):
    groups = defaultdict(list)
    for row in native:
        groups[row["sender"]].append(row)

    def summary(rows):
        waits = sorted(x["ms"] for x in rows)
        return dict(
            included=len(rows),
            failed=sum(not x["success"] for x in rows),
            bytes=sum(x["bytes"] for x in rows),
            p95_ms=waits[math.ceil(0.95 * len(rows)) - 1],
            max_ms=waits[-1],
            epochs=sorted({x["epoch"] for x in rows}),
        )

    return dict(
        total=summary(native),
        accounts={r[0]["role"]: summary(r) for r in groups.values()},
        hhi=sum((len(x) / len(native)) ** 2 for x in groups.values()),
        clock="submit to observed commit, including polling; no estimate for unsubmitted demand or censorship",
    )


def reconcile(folder, live=True):
    def get(n):
        return json.loads((folder / (n + ".json")).read_bytes())

    pin = get("pin")
    users = get("verified-users")
    native = get("native")
    orders = get("orders")
    final = get("final")
    outcome = get("outcome")
    org = outcome["organization"]
    accounts = outcome["accounts"]
    charter = get("charter")
    need(org == accounts["founder"] and charter["domain"] == pin, "domain")
    operators(get("operators"), get("deployment")["anchor"])
    need(len(users) == len(native) == len({u["hash"] for u in users}), "count")
    balances = Counter({accounts["seed"][2:]: outcome["opening_sponsorship"]})
    fees = Counter()
    jobs = {}
    grants = []
    closing = income = spent = capital = 0
    module = accounts["publisher"][2:] + "::agent_org"
    for row, u in zip(native, users):
        sender = u["sender"]
        need(
            all(
                u[k] == row[k]
                for k in (
                    "sender",
                    "version",
                    "hash",
                    "function",
                    "args",
                    "success",
                    "gas",
                    "sequence",
                )
            ),
            "proof mismatch",
        )
        need(accounts[row["role"]][2:] == sender, "principal")
        fee = u["gas"] - u["refund"]
        fees[sender] += fee
        balances[sender] -= fee
        if not u["success"]:
            continue
        f, a = u["function"], u["args"]
        num = lambda i: int.from_bytes(bytes.fromhex(a[i]), "little")
        if f == "transfer":
            need(sender == accounts["seed"][2:] and num(1) == 80_000_000, "funding")
            balances[sender] -= num(1)
            balances[a[0]] += num(1)
        elif f == "publish_package_txn":
            need(sender == accounts["publisher"][2:], "publisher")
        else:
            need(u["module"] == module, "module")
            if f == "create":
                need(
                    a[0] == "20" + digest(charter) and sender == org[2:] and not capital, "charter"
                )
                capital = num(3)
                balances[sender] -= capital
                closing += capital
            else:
                need(a[0] == org[2:], "org")
            if f == "pay":
                balances[sender] -= num(2)
                income += num(2)
                closing += num(2)
            if f == "grant":
                m = final["mandates"][len(grants)]
                need(
                    sender == address(accounts["controller"]) and num(2) in (5, 6),
                    "grant authority",
                )
                delegate = address(accounts["procA" if num(2) == 5 else "procB"])
                need(
                    address(m["agent"]) == delegate and address(m["beneficiary"]) == a[3],
                    "mandate parties",
                )
                need(
                    [num(i) for i in (1, 4, 5, 6, 7)]
                    == [
                        int(m[k]) for k in ("generation", "operation", "single", "ceiling", "until")
                    ],
                    "mandate limits",
                )
                grants.append((delegate, a[3], num(5)))
            if f == "reserve":
                delegate, beneficiary, limit = grants[num(3)]
                need(delegate == sender and num(4) <= limit and a[2] not in jobs, "authority")
                jobs[a[2]] = (beneficiary, num(4))
            if f == "settle":
                party, price = jobs.pop(a[1])
                balances[party] += price
                spent += price
                closing -= price
            if f == "ratify" and u["version"] == max(x["version"] for x in users if x["success"]):
                need(closing == int(final["distributed"]), "residual")
                balances[org[2:]] += closing
                closing = 0
        need(min(balances.values()) >= 0 and closing >= 0, "negative balance")
    need(
        not jobs
        and not closing
        and not int(final["open"])
        and not int(final["held"])
        and int(final["status"]) == 3,
        "liability",
    )
    known = {address(v) for v in accounts.values()}
    need(len(known) == len(accounts) and set(balances) == known, "unattributed account")
    need(len(grants) == len(final["mandates"]), "unproven grant")
    need(
        sum(balances.values()) + sum(fees.values()) == outcome["opening_sponsorship"],
        "fee reconciliation",
    )
    need(
        income == sum(o["amount"] for o in orders) == int(final["revenue"])
        and spent == int(final["spent"]) <= int(final["budget"]),
        "treasury",
    )
    need(
        capital == 11
        and income - spent == outcome["surplus"]
        and spent == sum(outcome[k] for k in ("procurement", "production", "verification")),
        "expenses",
    )
    txs = {u["version"]: u for u in users}
    need(len(orders) == sum(t["success"] and t["function"] == "pay" for t in users) == 9, "sales")
    need(
        len({o["id"] for o in orders}) == 9 and len({o["version"] for o in orders}) == 9,
        "duplicate",
    )
    need(
        {(o["conversation"]["client"], o["conversation"]["gateway"]) for o in orders}
        == {(i, j) for i in TOOLS for j in TOOLS},
        "coverage",
    )
    for o in orders:
        sale = txs[o["version"]]
        check_order(o, pin, org, sale)
        if outcome.get("recovery_matrix") or "rejected_retry" in o:
            original_endpoint = next(x["endpoint"] for x in native if x["hash"] == sale["hash"])
            check_recovery(o, original_endpoint, sale, txs.get(o.get("rejected_retry")))
    loss = outcome["loss"]
    need(orders[0]["version"] < loss < outcome["appointment"] < orders[1]["version"], "succession")
    need(
        all(not t["success"] for t in users if t["sender"] == org[2:] and t["version"] > loss),
        "stale authority",
    )
    need(
        any(
            t["function"] == "transfer"
            and t["args"][0] == orders[1]["terms"]["buyer"][2:]
            and t["version"] > loss
            for t in users
        ),
        "old buyer",
    )
    need(
        sum(t["success"] for t in users if t["function"] == "reserve" and t["version"] < loss) == 1,
        "race",
    )
    need(
        not get("consensus")["conflicts"] and len(get("reconstruction")["relationships"]) == 7,
        "consensus",
    )
    if (folder / "balances.json").exists():
        need(
            get("balances") == {k: balances[v[2:]] for k, v in accounts.items()},
            "REST balance drift",
        )
    if live:
        path = V / "private" / folder.name / "service-consumer/plant.sqlite"
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
            cuts = {k: json.loads(a) for k, a in db.execute("select id,artifact from cuts")}
        need(cuts == {o["id"]: o["bins"] for o in orders}, "consumer")
    return dict(
        sales=len(orders),
        capital=capital,
        revenue=income,
        payables=spent,
        residual=capital + income - spent,
        fees=sum(fees.values()),
        failed_fees=sum(u["gas"] - u["refund"] for u in users if not u["success"]),
        projected_balances={k: balances[v[2:]] for k, v in accounts.items()},
        fee_paid={k: fees[v[2:]] for k, v in accounts.items()},
        operating_after_all_lab_fees=income - spent - sum(fees.values()),
        fairness=fairness(native),
    )


if __name__ == "__main__":
    folder = R / (R / "cooperative").read_text().strip()
    out = reconcile(folder)
    put(folder / "reconciliation.json", out)
    print({k: v for k, v in out.items() if isinstance(v, int)}, out["fairness"]["total"])
