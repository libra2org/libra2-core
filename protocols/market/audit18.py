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
        if not (dir / "trace.ndjson").exists():
            continue

        for l in (dir / "trace.ndjson").read_text().splitlines():
            e = json.loads(l)
            v = e["data"]
            if e["type"] == "answered":
                a, r = v["x"], v["out"]
                for frame in [a, r]:
                    b = frame["b"]
                    require(b["pin"] == c["pin"] and b["version"] == "1.0.0-rc.1")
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
        consumed,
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
    cancellations = []
    active = {}
    stock = [32, 32, 32, 0]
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
                rec = certs.get(u["hash"])
                # The observer kills the failed supplier immediately after the
                # first readiness write, possibly before its local acknowledgement.
                if not rec:
                    require(
                        who == "mill"
                        and op == "ready"
                        and v["success"]
                        and v["args"] == ["00" * 8, "03" + "00" * 7]
                    )
                    intent = next(
                        e
                        for e in logs("intent")
                        if e["who"] == who
                        and e["data"]["op"] == op
                        and e["data"]["args"] == [0, 3]
                    )
                    rec = dict(
                        who=who,
                        ms=None,
                        data=dict(
                            op=op,
                            version=last,
                            h=u["hash"],
                            gas=fee,
                            success=True,
                            lost=True,
                            recoveredFromProof=True,
                        ),
                    )
                require(
                    rec["who"] == who and rec["data"]["gas"] == fee and op in ops(who)
                )
            if op in ("transfer", "publish_package_txn", "form"):
                setup += fee
            wave = m["period"] if m else -1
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
                require(who == "publisher" and m is None and u["success"])
            elif not v["success"]:
                bad.append([who, op, fee])
            else:
                old = m
                m = v["state"]
                require(m["tick"] == (old["tick"] + 1 if old else 1))
                if op == "form":
                    require(
                        not old
                        and m["active"] == 0
                        and all(not x["state"] for x in m["items"])
                    )
                    cash[who] -= 4240000
                else:
                    args = [
                        (
                            int.from_bytes(bytes.fromhex(x), "little")
                            if len(x) == 16
                            else x[2:]
                        )
                        for x in v["args"]
                    ]
                    i = args[0]
                    j = i % 9
                    r = m["items"][j]
                    o = old["items"][j]
                    if op == "admit":
                        stock[3] += 32
                    if op == "order":
                        require(
                            o["state"] == 0
                            and r["state"] == 1
                            and [
                                r[k]
                                for k in ("seller", "kind", "price", "fee", "terms")
                            ]
                            == args[2:]
                        )
                        require(
                            who == ROLES[r["payer"]]
                            and 220000 <= r["price"] <= 650000
                            and 0 <= r["fee"] <= 50000
                        )
                        cash[who] -= r["price"] + r["fee"]
                        orders.append(dict(i=i, buyer=who, ms=rec["ms"], **r))
                    if op == "book":
                        require(
                            o["state"] == 1
                            and r["state"] == 2
                            and who == ROLES[r["seller"]]
                            and o["rev"] == args[1]
                        )
                        stock[r["seller"] - 4] -= 1
                    if op in ("replace", "cancel"):
                        if o["state"] >= 2:
                            stock[o["seller"] - 4] += 1
                        if op == "cancel":
                            due = (
                                o["fee"]
                                if o["state"] == 3
                                and old["admitted"] & (1 << o["seller"])
                                else 0
                            )
                            cash[ROLES[o["seller"]]] += due
                            cash[ROLES[o["payer"]]] += o["fee"] + o["price"] - due
                            cancellations.append(
                                dict(
                                    i=i,
                                    paid=due,
                                    refund=o["fee"] + o["price"] - due,
                                    by=who,
                                )
                            )
                    if op == "settle":
                        require(i == wave and 0 < args[1] < 512)
                        for k, x in enumerate(old["items"]):
                            if not args[1] & (1 << k):
                                continue
                            require(x["state"] == 9 and m["items"][k]["state"] == 10)
                            n = wave * 9 + k
                            buyer = ROLES[12 if n % 3 == 0 else 1 + n % 3]
                            seller = ROLES[x["seller"]]
                            for dest, due in [
                                (seller, x["price"] - 105000 + x["fee"]),
                                ("review", 30000),
                                ("watcher", 20000),
                                ("rescue", 15000),
                                (who, 15000),
                            ]:
                                cash[dest] += due
                                income[dest] += due
                            use = next(
                                e["data"]
                                for e in logs("consumed")
                                if e["data"]["art"]["i"] == n and e["who"] == buyer
                            )
                            art = use["art"]
                            require(
                                h(art) == x["artifact"] == use["receipt"]
                                and h(art["t"]) == x["terms"]
                                and use["finished"]
                                == x["length"]
                                == art["t"]["part"]["length"]
                            )
                            validate(art, dict(n=1, allocated=1, good=x["score"]))
                            sales.append(
                                dict(
                                    i=n,
                                    seller=seller,
                                    buyer=buyer,
                                    actual=use["actual"],
                                    finish=rec["ms"],
                                    **{
                                        k: x[k]
                                        for k in (
                                            "price",
                                            "fee",
                                            "kind",
                                            "length",
                                            "score",
                                        )
                                    }
                                )
                            )
                live = [x for x in m["items"] if 1 <= x["state"] <= 9]
                busy = [0] * 4
                for x in m["items"]:
                    if 2 <= x["state"] <= 10:
                        k = x["seller"] - 4
                        lane = 1 << x["lane"]
                        require(not busy[k] & lane and lane < 32)
                        busy[k] |= lane
                require(m["stock"] == stock and min(stock) >= 0 and m["busy"] == busy)
                delivered = [x for x in m["items"] if 5 <= x["state"] <= 9]
                require(
                    m["bars"] == len(sales) + len(delivered)
                    and m["pieces"] == sum(x["length"] for x in sales + delivered)
                )
                require(
                    m["cash"] >= 3200000
                    and m["claim"] == 240000
                    and m["active"] == len(live)
                )
                require(m["bonds"] == sum((x["price"] + x["fee"]) // 8 for x in live))
                require(
                    m["escrow"] == sum(x["price"] + x["fee"] for x in live)
                    and m["cash"] + m["bonds"] == 4000000 + 25000 * len(sales)
                )
                require(
                    sum(cash.values())
                    + sum(gas.values())
                    + sum(m[k] for k in ("cash", "claim", "escrow", "bonds"))
                    == 100000000000
                )
                stages.append(dict(op=op, version=last, **m))
            if op not in ("transfer", "publish_package_txn"):
                rows.append(dict(wave=wave, who=who, ms=rec["ms"], **rec["data"]))
    require(
        dict(cash) == load(d / "balances.json")
        and m["period"] == 8
        and not m["escrow"]
        and not m["bonds"]
    )
    require(
        m["paid"] == sum(x["price"] for x in sales)
        and m["fees"]
        == sum(x["fee"] for x in sales) + sum(x["paid"] for x in cancellations)
    )
    require(m["refunds"] == sum(x["refund"] for x in cancellations))
    part = load(d / "partition.json")
    require(
        min(part["five"]) > max(part["four"])
        and not load(d / "consensus.json")["conflicts"]
    )
    require(
        any(x["lost"] for x in rows)
        and {x[1] for x in bad} == {"exercise", "settle", "book"}
        and sum(x[1] == "exercise" for x in bad) == 2
    )
    require(any({7, 10} <= {x["state"] for x in s["items"]} for s in stages))
    require(max(s["active"] for s in stages) == 9)
    opportunities = []
    for e in logs("decision"):
        q = e["data"]
        i = q["i"]
        offers = q["bids"]
        if q["method"] == 2:
            require(all([b["seller"], h(b)] in q["commits"] for b in offers))
        if q["live"]:
            f = next(l["data"] for l in logs("forecast") if l["data"]["i"] == i)
            need = f["need"]
            bids = []
            for b in offers:
                cost = b["price"] + b["fee"]
                if b["refuse"] or cost > q["limit"]:
                    continue
                if q["kind"] == 0 and q["forecast"] < 20:
                    continue
                if (
                    q["kind"] == 2
                    and q["forecast"] * (need["value"] + need["deadline"] - b["price"])
                    <= 100 * b["fee"]
                ):
                    continue
                bids.append((cost, b["seller"], b))
            require(q["selected"] == (min(bids)[2] if bids else None))
            order = next((x for x in orders if x["i"] == i), None)
            require(
                (not order and not bids) or order and h(q["selected"]) == order["terms"]
            )
            sale = next((x for x in sales if x["i"] == i), None)
            obs = next(
                (x["data"]["need"] for x in logs("revealed") if x["data"]["i"] == i),
                None,
            )
            if sale:
                require(sale["actual"] == obs)
            opportunities.append(
                dict(
                    **q,
                    buyer=e["who"],
                    need=need,
                    paid=bool(sale),
                    actual=obs,
                    benefit=need["value"] if sale and obs else 0
                )
            )
    require(len(opportunities) == 15)
    waves = []
    for p in [6, 7]:
        tx = [x for x in rows if x["wave"] == p]
        start = min(
            x["data"]["start"] for x in logs("decision") if x["data"]["i"] // 9 == p
        )
        finish = max(x["ms"] for x in tx if x["op"] == "settle")
        waits = [
            next(x["ms"] - x["elapsed"] for x in tx if x["op"] == "settle")
            - min(x["ms"] for x in tx if x["op"] == "consume")
        ]
        waves.append(
            dict(
                batch=c["series"][p - 6],
                gas=sum(x["gas"] for x in tx),
                tx=len(tx),
                ms=finish - start,
                orders=9,
                queue=waits[0],
                releaseGas=sum(x["gas"] for x in tx if x["op"] == "settle"),
            )
        )

    def workload(p):
        return sorted(
            (x["i"] % 9, x["price"], x["fee"], x["length"], x["score"], x["seller"])
            for x in sales
            if x["i"] // 9 == p
        )

    require(len(workload(6)) == 9 and workload(6) == workload(7))
    pairs = sorted(
        {
            c["lang"][x["buyer"]] + "-" + c["lang"][x["seller"]]
            for x in sales
            if x["i"] >= 54
        }
    )
    require(len(pairs) == 9)
    out = dict(
        pin=c["pin"],
        users=len(users),
        gas=sum(gas.values()),
        fees=fees,
        setup=setup,
        byRole=gas,
        income=income,
        balances=cash,
        stages=stages,
        orders=orders,
        sales=sales,
        cancellations=cancellations,
        opportunities=opportunities,
        prices=[x["data"] for x in logs("pricing")],
        pairs=pairs,
        final=m,
        rows=rows,
        bad=bad,
        waves=waves,
        partition=part,
    )
    dest = d / "audit.json"
    if dest.exists():
        require(load(dest) == out)
    elif not (R / "checksums.sha256").exists():
        save(dest, out)
    else:
        raise ValueError("missing sealed audit")
    print(
        c["pin"],
        len(users),
        sum(gas.values()),
        len(sales),
        m["paid"],
        m["fees"],
        waves,
        flush=True,
    )


def h(x):
    return hashlib.sha256(json.dumps(x, separators=(",", ":")).encode()).hexdigest()


def validate(a, m):
    parts = a["g"]["need"]["parts"]
    material = a["material"]
    sched = a["schedule"]
    require(len(parts) == m["n"] and len(material["bars"]) == m["allocated"])
    length = [0] * m["allocated"]
    require(len(material["pieces"]) == len(parts))
    for i, (p, x) in enumerate(zip(parts, material["pieces"])):
        j = x["bar"]
        require(
            x["i"] == i
            and x["length"] == p["length"]
            and x["kerf"] == 1
            and length[j] == x["start"]
            and material["bars"][j]["grade"] == p["grade"]
        )
        length[j] += x["length"] + 1
    require(
        all(
            length[j] + b["left"] == 100 and b["left"] >= 0
            for j, b in enumerate(material["bars"])
        )
    )
    t = [p["release"] for p in parts]
    phase = [0] * len(parts)
    last = [0] * 3
    grade = [None] * 3
    for x in sched["seq"]:
        i, j, b = x["i"], x["j"], x["m"]
        p = parts[i]
        require(
            j == phase[i]
            and b in (j, j + 1)
            and x["start"] >= max(t[i], last[b])
            and x["end"] <= p["due"]
        )
        require(
            x["end"] - x["start"]
            == p["work"][j] + int(b == 1) + 2 * int(grade[b] not in (None, p["grade"]))
        )
        require(
            all(
                x["start"] >= end or x["end"] <= begin
                for begin, end in [[(12, 17)], [(0, 3), (27, 31)], [(9, 13), (40, 44)]][
                    b
                ]
            )
        )
        t[i] = last[b] = x["end"]
        grade[b] = p["grade"]
        phase[i] += 1
    require(all(i == 2 for i in phase) and max(last) == sched["score"] == m["good"])


if __name__ == "__main__":
    for d in runs():
        audit(d)
