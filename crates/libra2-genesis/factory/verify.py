"""Offline independent economic replay from certified native transactions."""

import sys
from pathlib import Path
from wire import *
from sheet import *


def member(buy, work, root):
    return dict(
        buy=buy,
        work=work,
        generation=0,
        root=root,
        until=512,
        status="active",
        spent=0,
        sales=0,
        buys=0,
        calls=0,
        child=False,
    )


def hx(data):
    return bytes(data).hex()


def ledger_job_ok(row, count):
    return (
        row["limits"]["task"] == row["task"]
        and row["limits"]["job"] == row["job"]
        and row["paid"] <= row["limits"]["budget"]
        and bool(count) == row["used"]
        and row["base"] == shelf(row["task"])
        and row["saved"] == row["initial"] - count
    )


def reconcile(d, check_proofs=True):
    import lab

    if check_proofs:
        lab.audit(d)
    proof, *replicas = read(d / "proof.json")
    genesis = read(d / "deployment.json")
    c = genesis["charter"]
    dep = digest("deployment", genesis["anchor"])
    assert (
        proof["anchor"] == genesis["anchor"]
        and dep == read(d / "pin.json")
        and len(replicas) == 7
    )
    assert genesis["anchor"]["chain"] == 4 and c["lab"] and c["max_orders"] == 32
    assert (
        genesis["anchor"]["unique"] == c["nonce"]
        and genesis["anchor"]["policy"] == c["policy"]
    )
    assert len(c["seats"]) == 7 and len(c["founders"]) == 3
    public = (
        [hx(x) for x in c["seats"]]
        + [hx(c["issuer"])]
        + [hx(x) for a in c["founders"] for x in a["roles"]]
    )
    assert len(set(public)) == len(public) == 17 and "00" * 32 not in public
    roles = [list(map(hx, x["roles"])) for x in c["founders"]]
    book = dict(
        charter=hx(genesis["anchor"]["charter"]),
        deployment="",
        issuer=hx(c["issuer"]),
        gas=[x[2] for x in roles],
        members=[member(k[0], k[1], i) for i, k in enumerate(roles)],
        rev=0,
        sequence=[0, 0, 0],
        cash=[300, 0, 0],
        retained=[0, 0, 0],
        escrow=0,
        income=0,
        active=None,
        paid=[],
        consumed=[],
        old_keys=[],
        delegates=[0, 1, 2],
        preference=0,
    )
    payments = {}
    refunds = {}
    last = 0
    previous_time = 0
    gas = 0
    for e in proof["events"]:
        cmd, sigs = e["packet"]
        net, rev, i, g, payer, end, act = cmd
        m = book["members"][i]
        now = e["time_us"]
        q = book["active"]
        assert (
            rev == book["rev"] + 1
            and net == dep
            and now >= previous_time
            and now < end <= now + 30000000
            and g == m["generation"]
            and e["version"] > last
        )
        assert (
            e["revision"] == rev
            and e["actor"] == payer
            and payer in range(3)
            and len(act) == 1
            and rev <= 512
        )
        last = e["version"]
        previous_time = now
        gas += e["gas"]

        def live(x):
            return x["status"] == "active" and x["until"] >= rev

        op, data = next(iter(act.items()))
        assert rev > 1 or op == "Activate"
        if op != "Status":
            assert live(m)
        keys = [m["buy"]]
        if op == "Activate":
            assert rev == 1 and i == 0 and data == dep
            book["deployment"] = dep
            keys = [x["buy"] for x in book["members"]]
        elif op == "Open":
            assert q == None and book["deployment"] == dep
            bid, sig, t, baseline = data
            (
                net1,
                service,
                rid,
                b,
                seller,
                generation,
                k,
                start,
                target,
                cost,
                due,
                rnd,
            ) = bid
            provider = book["members"][seller]
            assert (
                live(provider)
                and provider["root"] != m["root"]
                and provider["generation"] == generation
            )
            assert (
                valid(provider["work"], "quote", bid, sig)
                and net1 == net
                and service == "sheet.layout.v1"
                and b == i
            )
            assert (
                start == inspect(t, baseline)
                and 0 < target < start
                and k == digest("task", t)
                and 0 < cost <= min(12, 8 * (start - target), book["cash"][i])
            )
            assert (
                len(bytes.fromhex(rid)) == 32
                and int(rid, 16) > 0
                and len(book["consumed"]) < 32
                and provider["sales"] < 150
            )
            assert (
                k not in book["paid"]
                and rid not in book["consumed"]
                and end == due
                and rnd <= 2
            )
            book["cash"][i] -= cost
            book["income"] = min(book["retained"][i], cost)
            book["retained"][i] -= book["income"]
            m["spent"] += cost
            m["buys"] += 1
            book["consumed"].append(rid)
            book.update(active=bid, escrow=cost)
            assert (
                m["spent"] <= 1350
                and sum(x["spent"] for x in book["members"] if x["root"] == m["root"])
                <= 1800
            )
        elif op == "Deliver":
            job, t, plan = data
            assert (
                q
                and i == q[4]
                and job == digest("quote", q)
                and now < q[10] == end
                and q[6] == digest("task", t)
            )
            assert 0 < inspect(t, plan) <= q[8] and q[6] not in payments
            keys = [m["work"]]
            book["cash"][i] += book["escrow"]
            book["retained"][i] += book["escrow"]
            m["sales"] += 1
            payments[q[6]] = dict(quote=q, plan=plan, tx=e["hash"], rev=rev)
            book["paid"].append(q[6])
            book.update(active=None, escrow=0, income=0)
        elif op == "Expire":
            assert q and data == digest("quote", q) and now >= q[10]
            book["cash"][q[3]] += book["escrow"]
            book["retained"][q[3]] += book["income"]
            refunds[data] = q[9]
            book.update(active=None, escrow=0, income=0)
        elif op == "Status":
            actor, expiry, state = data
            assert state in ["active", "suspended", "retired", "revoked"]
            assert (
                actor == i
                and m["status"] not in ("revoked", "retired")
                and rev <= expiry <= 512
            )
            keys = [book["issuer"]] + ([m["buy"]] if state == "active" else [])
            m.update(status=state, until=expiry)
        elif op in ["Rotate", "Child"]:
            buy, work = data
            keys.extend([book["issuer"], buy, work])
            assert len(book["old_keys"]) < 24 and all(
                key not in [*book["gas"], book["issuer"]]
                and bytes.fromhex(key).hex() == key
                and int(key, 16) > 0
                for key in [buy, work]
            )
            assert buy != work and all(
                k not in book["old_keys"]
                and all(k not in [x["buy"], x["work"]] for x in book["members"])
                for k in [buy, work]
            )
            if op == "Rotate":
                book["old_keys"].extend([m["buy"], m["work"]])
                m.update(buy=buy, work=work, generation=g + 1)
            else:
                assert (
                    len(book["members"]) < 12
                    and m["sales"] >= 3
                    and m["buys"] >= 1
                    and not m["child"]
                    and book["retained"][i] >= 12
                    and book["cash"][i] >= 21
                )
                m["child"] = True
                book["members"].append(member(buy, work, m["root"]))
                book["cash"][i] -= 12
                book["cash"].append(12)
                book["retained"][i] -= 12
                book["retained"].append(0)
        elif op == "Delegate":
            assert m["root"] == i == book["members"][data]["root"] and live(
                book["members"][data]
            )
            book["delegates"][i] = data
        elif op == "Vote":
            assert i == book["delegates"][0] and data in [0, 1]
            keys = [book["members"][j]["buy"] for j in book["delegates"]]
            assert all(
                live(book["members"][j]) and book["members"][j]["root"] == r
                for r, j in enumerate(book["delegates"])
            )
            book["preference"] = data
        else:
            raise ValueError(op)
        assert len(sigs) == len(keys) and all(
            valid(k, "intent", cmd, s) for k, s in zip(keys, sigs)
        )
        m["calls"] += 1
        book["rev"] = rev
        book["sequence"][payer] += 1
        assert sum(x["calls"] for x in book["members"] if x["root"] == m["root"]) <= 700
        assert all(book[k] == e[k] for k in ["cash", "retained", "escrow"])
        assert (
            m["calls"] <= 500
            and book == e["book"]
            and sum(book["cash"]) + book["escrow"] == 300
        )
        assert all(0 <= a <= b for a, b in zip(book["retained"], book["cash"]))
    assert (
        proof["terminal"] == book
        and book["escrow"] == 0
        and len(book["consumed"]) == len(payments) + len(refunds)
    )
    assert [x["replica"] for x in replicas] == list(range(7)) and all(
        x["power"] == 70 and x["status"] == "PASS" and x["version"] >= last
        for x in replicas
    )
    assert all(
        x["cash"] == book["cash"]
        and x["verified"] == book["rev"]
        and x["threshold"] == 47
        and x["escrow"] == 0
        for x in replicas
    )
    used = set()
    for i in range(3):
        inventory = 2400
        rows = sorted(
            [read(p) for p in d.glob(f"s{i}-done-*")], key=lambda row: row["job"]
        )
        for row in rows:
            task = row["task"]
            plan = row["plan"]
            k = digest("task", task)
            count = inspect(task, plan)
            assert (
                row["sheets"] == count
                and row["task_id"] == k
                and row["inventory"] == [inventory, inventory - count]
                and row["initial"] == inspect(task, row["base"])
            )
            inventory -= count
            assert inventory >= 0 and ledger_job_ok(row, count)
            if row["paid"]:
                p = payments[k]
                assert (
                    p["quote"][3] == i
                    and p["quote"][4] == row["provider"]
                    and digest("quote", p["quote"]) == row["proof"]["operation"]
                    and p["quote"][9] == row["paid"]
                    and p["plan"] == plan
                    and row["proof"]["tx"] == p["tx"]
                    and k not in used
                )
                used.add(k)
            if row["action"] == "refund":
                assert row["proof"]["operation"] in refunds
        if rows:
            ledger = read(d / f"s{i}-ledger.json")
            assert ledger["stock"] == inventory and all(
                ledger["results"][str(x["job"])] == x for x in rows
            )
            served = [x for x in rows if x["sheets"]]
            if served:
                last_used = served[-1]
                assert ledger["next"] == [
                    last_used["job"],
                    last_used["task_id"],
                    last_used["plan"],
                    inventory,
                ]
    return dict(
        name=d.name,
        rev=book["rev"],
        paid=len(payments),
        consumed=len(used),
        unused=len(payments) - len(used),
        refunded=len(refunds),
        cash=book["cash"],
        retained=book["retained"],
        escrow=0,
        gas=gas,
    )


if __name__ == "__main__":
    for f in sys.argv[1:]:
        print(json.dumps(reconcile(Path(f))), flush=True)
