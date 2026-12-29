"""Independent reconstruction from authenticated transaction bytes and public conversations."""

import os, sys, hashlib, json, statistics, collections, math
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

R = Path(os.environ["R"])


def check(ok, why="inconsistent evidence"):
    if not ok:
        raise ValueError(why)


def wire(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":")).encode()


def digest(x):
    return hashlib.sha256(wire(x)).hexdigest()


def load(out, name):
    return json.loads((out / (name + ".json")).read_bytes())


def run_dir():
    d = R / (R / "exchange").read_text().strip()
    check(d.resolve().parent == R.resolve())
    return d


def decode(events, public, queues):
    def signature(pkt, who):
        check(set(pkt) == {"body", "signature"})
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public["peers"][who]["key"])).verify(
            bytes.fromhex(pkt["signature"]), wire(pkt["body"])
        )
        b = pkt["body"]
        check(b["actor"] == who and b["domain"] == public["domain"])
        return b

    def envelope(q, r, a, b):
        req = signature(q, a)
        ret = signature(r, b)
        check(req["version"] == ret["version"] == "0.5.0" and req["to"] == b)
        check(ret["request"] == digest(q) and req["expires"] == ret["expires"])
        return ret["result"]

    seen = set()
    orders = {}
    for who, frames in events.items():
        n = who[-1]
        wallet = "wallet" + n
        jobs = []
        for q, r in frames:
            b = q["body"]
            gate = b["to"]
            check(b["id"] not in seen and gate in ("gate" + n, "spare" + n))
            seen.add(b["id"])
            res = envelope(q, r, who, gate)
            if "pair" not in res:
                continue
            ask, reply = res["pair"]
            dest = b["params"]["peer"]
            check(ask["body"]["method"] == "market.relay" and ask["body"]["params"] == q)
            result = envelope(ask, reply, gate, dest)
            m = b["method"]
            if m == "market.demand" and "decline" not in result:
                job = signature(result, "customer")["data"]
                key = digest(result)
                check(key not in orders and job["buyer"] == who)
                orders[key] = o = dict(owner=wallet, job=job, offers={}, gate=gate)
                jobs.append(o)
            elif m == "quote.request":
                d = signature(result, dest)["data"]
                check(d["id"] == key)
                o["offers"][dest] = d
            elif m == "agreement.accept":
                d = signature(result, dest)["data"]
                check(
                    len(o["offers"]) >= 2
                    and d == dict(o["offers"][dest], price=b["params"]["input"]["bid"])
                )
                o.update(terms=digest(result), seller=dest, agreement=d)
            elif m == "intent.authorize":
                ticket = signature(result, wallet)["data"]
                check(
                    ticket["terms"] == o["terms"] and ticket["id"] == key and ticket["buyer"] == who
                )
                o.update(ticket=ticket, portable=digest(result))
            elif m == "delivery.produce":
                artifact = signature(result, o["seller"])["data"]
                bins = artifact["result"]
                stock = o["agreement"]["stock"]
                check(artifact["id"] == key and sorted(sum(bins, [])) == sorted(job["items"]))
                check(
                    len(bins) >= len(stock)
                    and all(
                        sum(row) <= (stock[i] if i < len(stock) else 100)
                        for i, row in enumerate(bins)
                    )
                )
                o.update(artifact=digest(result), bins=bins)
            elif m == "verification.check":
                v = signature(result, "verifier")["data"]
                check(v["hash"] == o["artifact"] and v["id"] == key)
                o.update(proof=digest(result), saved=v["saved"])
            elif m == "recovery.inspect":
                obs = signature(result, "observer")["data"]
                check(
                    gate == "spare" + n
                    and obs["id"] == key
                    and obs["artifact"] == o["artifact"]
                    and obs["status"] == "settled"
                    and digest(b["params"]["input"]) == o["portable"]
                )
                o["recovered"] = True
            elif m == "delivery.consume":
                check(
                    o["recovered"]
                    and result["id"] == key
                    and result["saved"] == o["saved"]
                    and result["sale"] == min(1200000, o["saved"] * 600000)
                )
                check(o.setdefault("sale", result["sale"]) == result["sale"])
        check(queues[who] == [j["bins"] for j in jobs] and jobs[0]["gate"] == "gate" + n)
    return orders


def replay(out, detail=None):
    c = load(out, "public")
    accounts = {v[2:]: k for k, v in c["addresses"].items()}
    check(c["domain"] == load(out, "pin") and len(accounts) == len(c["addresses"]))
    orders = decode(load(out, "dialogs"), c, load(out, "queues"))
    users = load(out, "verified-users")
    books = load(out, "books")
    assets = collections.Counter(seed=100_000_000_000)
    fees = collections.Counter()
    seq = collections.Counter()
    treasuries = {}
    settled = set()
    active = {}
    native = load(out, "native")
    latencies = collections.defaultdict(list)
    check(len(users) == len(native))
    for row, t in zip(users, native):
        check(
            all(
                row[k] == t[k]
                for k in (
                    "hash",
                    "version",
                    "args",
                    "sequence",
                    "sender",
                    "function",
                    "gas",
                    "success",
                )
            )
        )
        a = accounts[row["sender"]]
        check(a == t["role"] and row["sequence"] == seq[a])
        seq[a] += 1
        fee = row["gas"] - row["refund"]
        fees[a] += fee
        assets[a] -= fee
        f = row["function"]
        latencies[a].append(t["ms"])
        if not row["success"]:
            continue
        args = row["args"]
        num = lambda i: int.from_bytes(bytes.fromhex(args[i]), "little")
        name = lambda i: accounts[args[i]]
        if f == "transfer":
            check(a == "seed" and num(1) == 80000000)
            assets[a] -= num(1)
            assets[name(0)] += num(1)
            continue
        if f == "publish_package_txn":
            check(a == "publisher")
            continue
        check(row["module"] == c["target"][2:])
        if f == "found":
            capital = num(2)
            assets[a] -= capital
            treasuries[a] = [capital, 0, 0, 0]
            continue
        if f == "close":
            check(not treasuries[a][2])
            assets[a] += sum(treasuries[a][:2])
            treasuries[a][:2] = [0, 0]
            continue
        org = name(0)
        b = treasuries[org]
        if f == "reserve":
            k = args[2][2:]
            check(args[2] == "20" + k and k not in active)
            active[k] = num(8) + num(9)
            b[2] += active[k]
            if org == "trial":
                continue
            o = orders[k]
            d = o["agreement"]
            check(
                a == org == o["owner"]
                and num(1) == 1
                and args[3] == "20" + o["terms"]
                and name(4) == o["seller"]
                and name(5) == "verifier"
                and name(6) == "customer"
            )
            check(
                [num(j) for j in (7, 8, 9, 10)] == [1, d["price"], d["fee"], d["due"]]
                and active[k] == o["ticket"]["amount"]
            )
            check(0 < b[2] <= 650000 and b[0] + b[1] - b[2] >= 800000 and b[2] + b[3] <= 2000000)
            o["stage"] = 1
        elif f == "cancel":
            check(org == "trial")
            b[2] -= active.pop(args[1][2:])
        elif f in ("deliver", "certify", "settle", "purchase"):
            k = args[1][2:]
            o = orders[k]
            d = o["agreement"]
            check(
                org == o["owner"]
                and o["stage"] == 1 + ["deliver", "certify", "settle", "purchase"].index(f)
            )
            o["stage"] += 1
            if f == "deliver":
                check(a == o["seller"] and args[2:] == ["20" + o["terms"], "20" + o["artifact"]])
            if f == "certify":
                check(
                    a == "verifier"
                    and args[2:4] == ["20" + o["artifact"], "20" + o["proof"]]
                    and num(4) == d["price"]
                )
            if f == "settle":
                check(k not in settled and args[2] == "20" + o["terms"])
                amount = active.pop(k)
                settled.add(k)
                income = min(amount, b[1])
                b[1] -= income
                b[0] -= amount - income
                b[2] -= amount
                b[3] += amount
                o["reinvested"] = income
                assets[o["seller"]] += d["price"]
                assets["verifier"] += d["fee"]
            if f == "purchase":
                check(a == "customer" and num(3) == o["sale"] and args[2] == "20" + o["artifact"])
                assets[a] -= num(3)
                b[1] += num(3)
        else:
            check(
                f in ("vote", "succeed", "catalog", "restrict") and org in ("trial", "mill", "yard")
            )
    check(not active and settled == set(orders) and all(o["stage"] == 5 for o in orders.values()))
    for a, b in treasuries.items():
        t = books[a]
        check(
            b
            == [
                int(t["principal"]["value"]),
                int(t["income"]["value"]),
                int(t["held"]),
                int(t["spent"]),
            ],
            a,
        )
        if a.startswith("wallet"):
            for r in t["orders"]:
                check(int(r["from_revenue"]) == orders[r["id"][2:]]["reinvested"])
    check(dict(assets) == load(out, "balances"), "account balances")
    held = sum(sum(b[:2]) for b in treasuries.values())
    check(sum(assets.values()) + held + sum(fees.values()) == 100_000_000_000)
    trades = load(out, "trades")
    check(len(trades) == len(orders) and {x["id"] for x in trades} == set(orders))
    for t in trades:
        o = orders[t["id"]]
        check(
            t["bid"] == o["agreement"]["price"]
            and t["fee"] == o["agreement"]["fee"]
            and t["sale"] == o["sale"]
            and t["saved"] == o["saved"] == t["local"] - t["used"]
        )

    def stats(values):
        return dict(
            n=len(values),
            mean=round(statistics.mean(values), 2),
            p95=sorted(values)[math.ceil(0.95 * len(values)) - 1],
            maximum=max(values),
        )

    if detail is not None:
        detail.update(orders)
    return dict(
        transactions=len(users),
        rejects=sum(not u["success"] for u in users),
        fees=fees,
        gas=sum(fees.values()),
        outside=sum(assets.values()),
        books=held,
        settled=len(settled),
        reinvested=sum(o["reinvested"] for o in orders.values()),
        verification=sum(t["fee"] for t in trades),
        purchases=sum(t["bid"] for t in trades),
        revenue=sum(t["sale"] for t in trades),
        bars=sum(t["saved"] for t in trades),
        inclusion={a: stats(v) for a, v in latencies.items()},
    )


if __name__ == "__main__":
    d = run_dir()
    result = replay(d)
    print({k: v for k, v in result.items() if type(v) == int})
    (d / "accounting.json").write_text(json.dumps(result, indent=2))
