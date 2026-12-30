"""Cold reconstruction. No node, private key, RPC balance or online decision code."""

from common import *
from collections import Counter
from statistics import median
import math, concurrent.futures as cf
from nacl.signing import VerifyKey

R = Path(os.environ["R"])


def runs():
    names = (R / "campaigns").read_text().splitlines()
    require(0 < len(names) <= 3 and len(set(names)) == len(names))
    for n in names:
        require((R / n).resolve().parent == R.resolve() and not (R / n).is_symlink())
    return [R / n for n in names]


def trace(d, c):
    events = []
    consumed = []
    resources = {}
    ids = set()
    for dir in sorted((d / "actors").iterdir()):
        n = dir.name
        resources[n] = load(dir / "resources.json")
        consumed.extend(load(f) for f in dir.glob("consumed-*.json"))
        for l in (dir / "trace.ndjson").read_text().splitlines():
            e = json.loads(l)
            v = e["data"]
            if e["type"] == "answered":
                a, r = v["x"], v["out"]
                for frame in [a, r]:
                    b = frame["b"]
                    require(b["pin"] == c["pin"] and b["version"] == "0.8.0")
                    pub = VerifyKey(bytes.fromhex(c["peers"][b["from"]]["key"]))
                    pub.verify(
                        json.dumps(b, separators=(",", ":")).encode(),
                        bytes.fromhex(frame["s"]),
                    )
                x = a["b"]
                y = r["b"]
                require(
                    x["from"] == n == y["to"]
                    and x["to"] == y["from"]
                    and x["id"] == y["id"]
                    and x["method"] == y["method"]
                    and x["id"] not in ids
                )
                require(
                    y["request"]
                    == hashlib.sha256(
                        json.dumps(a, separators=(",", ":")).encode()
                    ).hexdigest()
                )
                ids.add(x["id"])
            events.append(dict(e, who=n))
    return (
        sorted(events, key=lambda e: e["ms"]),
        sorted(consumed, key=lambda x: x["duty"]["cycle"]),
        resources,
    )


def p95(a):
    return sorted(a)[math.ceil(0.95 * len(a)) - 1]


def audit(d):
    c = load(d / "config.json")
    users = load(d / "verified-users.json")
    require(
        c["charter"] == digest(c["rules"])
        and c["pin"] == load(d / "pin.json")
        and c["addresses"] == c["rules"]["addresses"]
        and c["peers"] == c["rules"]["peers"]
    )
    require(c["waypoint"] == load(d / "deployment.json")["anchor"]["waypoint"])
    a = c["addresses"]
    index = {v[2:]: k for k, v in a.items()}
    cash = Counter(seed=100000000000)
    seq = Counter()
    gas = Counter()
    fees = Counter()
    income = Counter()
    events, consumed, resources = trace(d, c)

    def logs(tag):
        return [e for e in events if e["type"] == tag]

    certs = {e["data"]["h"]: e for e in logs("confirmed")}
    rows = []
    sales = []
    orders = []
    stages = []
    m = None
    last = -1
    bad = []
    setup = 0

    def verify(x):
        return proof(d, c, x["hash"])

    with cf.ThreadPoolExecutor(3) as pool:
        for u, v in zip(users, pool.map(verify, users), strict=True):
            require(
                all(
                    u[k] == v[f]
                    for k, f in dict(
                        hash="tx_hash",
                        version="version",
                        sender="payer",
                        function="function",
                        sequence="sequence",
                        args="args",
                        gas="gas",
                        refund="storage_refund",
                        success="success",
                    ).items()
                )
            )
            who = index[v["payer"]]
            op = v["function"]
            fee = v["gas"]
            require(
                v["version"] > last
                and seq[who] == v["sequence"]
                and fee == v["gas_used"] * 100 - v["storage_refund"]
            )
            last = v["version"]
            seq[who] += 1
            cash[who] -= fee
            gas[who] += fee
            fees[op] += fee
            if op not in ("transfer", "publish_package_txn"):
                rec = certs[u["hash"]]
                require(
                    rec["who"] == who and rec["data"]["gas"] == fee and op in ops(who)
                )
            if op in ("transfer", "publish_package_txn", "form", "restrict"):
                setup += fee
            if who == "seed":
                require(
                    m is None
                    and op == "transfer"
                    and u["success"]
                    and int.from_bytes(bytes.fromhex(u["args"][1]), "little")
                    == 80000000
                )
                cash[who] -= 80000000
                cash[index[u["args"][0]]] += 80000000
            elif op == "publish_package_txn":
                require(m is None and who == "publisher" and u["success"])
            elif not v["success"]:
                bad.append([who, op, fee])
            else:
                old = m
                m = v["state"]
                require(m["tick"] == (old["tick"] + 1 if old else 1))
                if old:
                    require(
                        m["revision"] == old["revision"] + int(op == "rotate")
                        and m["used"] == old["used"] + int(op == "cut")
                    )
                    require(m["cycle"] == old["cycle"] + int(op == "settle"))
                    cash["director"] -= m["frozen"] - old["frozen"]
                if op == "form":
                    cash[who] -= 4240000
                if op == "order":
                    cash[who] -= m["demand"]
                    orders.append(rec["ms"] - rec["data"]["elapsed"])
                if op == "review":
                    require(
                        who
                        == ROLES[
                            9 + m["revision"] if m["provider"] == 8 else m["provider"]
                        ]
                    )
                if op == "settle":
                    n = old["cycle"]
                    require(old["stage"] == 10 and n == len(sales))
                    x = consumed[n]
                    vals = [old[k] for k in ("a", "b", "c")]
                    times = [max(i, sum(vals) - i) for i in vals]
                    require(
                        x["duty"]["cycle"] == n
                        and x["duty"]["contract"] == old["contract"]
                        and times[x["layout"]["single"]]
                        == min(times)
                        == old["result"]
                        == x["layout"]["time"]
                        and x["saved"] == sum(vals) - min(times)
                    )
                    machine = ROLES[old["machine"]]
                    provider = ROLES[old["provider"]]
                    client = ROLES[old["customer"]]
                    for k, val in [
                        (machine, old["production"]),
                        (provider, old["fee"]),
                        ("director", 110000),
                    ]:
                        cash[k] += val
                        income[k] += val
                    sales.append(
                        dict(
                            cycle=n,
                            machine=machine,
                            provider=provider,
                            customer=client,
                            pair=c["lang"][client] + "/" + c["lang"][machine],
                            price=old["demand"],
                            cost=old["production"],
                            service=old["fee"],
                            saved=x["saved"],
                            latency=rec["ms"] - orders[-1],
                            gas=0,
                        )
                    )
                require(
                    m["cash"] >= 3200000
                    and m["claim"] == 240000
                    and m["used"] + sum(m["stock"]) == m["issued"] == 4
                    and m["services"] <= 640000
                )
                require(
                    m["cash"] + m["costs"]
                    == 4000000 + m["income"] - m["fuel"] - m["expenditure"]
                )
                stages.append(m)
            locked = (
                sum(m[k] for k in ("cash", "frozen", "demand", "claim", "costs"))
                if m
                else 0
            )
            require(
                min(cash.values()) >= 0
                and sum(cash.values()) + sum(gas.values()) + locked == 100000000000
            )
            rows.append(
                dict(
                    v=last,
                    id=u["hash"],
                    actor=who,
                    operation=op,
                    gas=fee,
                    refund=v["storage_refund"],
                    ok=v["success"],
                    balance=cash[who],
                    gasWallet=cash["director"],
                    assets=locked,
                    tick=m["tick"] if m else 0,
                    cycle=len(orders) - 1,
                )
            )
    for r in rows:
        if r["cycle"] >= 0 and r["operation"] != "wind":
            sales[r["cycle"]]["gas"] += r["gas"]
    require(
        dict(cash) == load(d / "balances.json")
        and len(sales) == len(consumed) == 4
        and m["stage"] == 12
        and m["revision"] == 7
        and m["used"] == 4
        and not m["costs"]
        and not m["demand"]
    )
    require(
        sorted(k[1] for k in bad) == ["review", "settle"]
        and len(logs("replacement")) == len(logs("restricted")) == 1
    )
    require(
        len([r for r in logs("confirmed") if r["data"]["lost"]]) == 2
        and sum(r["operation"] == "rotate" for r in rows) == 7
    )
    require(
        m["frozen"] + gas["director"] > 80000000
        and m["income"] == sum(s["price"] for s in sales)
    )
    part = load(d / "partition.json")
    cons = load(d / "consensus.json")
    recon = load(d / "reconstruction.json")
    require(
        min(part["five"]) > max(part["four"])
        and not cons["conflicts"]
        and len(recon["relationships"]) == 7
        and all(x["users"] == len(rows) for x in recon["relationships"])
    )
    require(
        sum(
            r["v"] > max(part["four"]) and r["operation"] == "settle" and r["ok"]
            for r in rows
        )
        == 3
    )
    result = dict(
        pin=c["pin"],
        transactions=len(rows),
        aborts=bad,
        gas=sum(gas.values()),
        setupGas=setup,
        net=m["income"] - m["expenditure"] - gas["director"],
        cash=m["cash"],
        frozen=m["frozen"],
        claim=m["claim"],
        revenue=m["income"],
        expenditure=m["expenditure"],
        gasPaid=m["fuel"],
        fees=fees,
        burn=gas,
        balances=cash,
        earnings=income,
        margin={n: income[n] - gas[n] for n in a},
        orders=sales,
        partition=part,
        resources=resources,
        wire=sum(e["data"]["bytes"] for e in logs("answered")),
        dialogs=len(logs("answered")),
        epochs=len(recon["schedules"]),
        ledger=rows,
        states=stages,
    )
    if (R / "checksums.sha256").exists():
        require(load(d / "audit.json") == result)
    else:
        save(d / "audit.json", result)
    print(
        d.name,
        len(rows),
        result["gas"],
        result["net"],
        [r["pair"] for r in sales],
        flush=True,
    )
    return result


if __name__ == "__main__":
    out = list(map(audit, runs()))
    require(len(set(r["pin"] for r in out)) == len(out))
    if len(out) == 3:
        require(len(set(x["pair"] for r in out for x in r["orders"])) == 9)
