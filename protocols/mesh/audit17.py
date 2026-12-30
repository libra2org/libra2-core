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
                    require(b["pin"] == c["pin"] and b["version"] == "0.9.0")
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
            if op in ("transfer", "publish_package_txn", "form"):
                setup += fee
            wave = m["cycle"] if m else -1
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
                    require(m["cycle"] == 0 and not old)
                    cash[who] -= 4240000
                else:
                    require(
                        wave == int.from_bytes(bytes.fromhex(v["args"][0]), "little")
                    )
                    require(
                        m["cycle"]
                        == wave
                        + int(
                            op == "cancel"
                            or (op == "settle" and m["paid"] == m["full"])
                        )
                    )
                    require(m["revision"] == old["revision"] + int(op == "rotate"))
                if op == "open":
                    t0 = rec["ms"] - rec["data"]["elapsed"]
                    cash[who] -= m["demand"]
                    require(m["price"] * (1 if wave == 1 else m["n"]) == m["demand"])
                    graph = next(
                        e["data"] for e in logs("agreement") if e["data"]["k"] == wave
                    )
                    require(
                        h(graph) == m["graph"]
                        and m["price"] == graph["price"] <= graph["need"]["ceiling"]
                        and graph["minimum"] <= m["price"]
                    )
                    require(
                        all(
                            any(
                                r["data"]["out"]["b"]["data"] == q
                                and r["data"]["out"]["b"]["from"] == ROLES[q["owner"]]
                                for r in logs("answered")
                            )
                            for q in graph["selected"]
                        )
                    )
                if op == "join":
                    cash[who] -= m["price"]
                if op == "cancel":
                    cash[who] += old["demand"]
                if op == "attest":
                    for f, x in [("check_gas", "inspect"), ("rescue_gas", "standby")]:
                        require(
                            m[f]
                            == min(
                                10000,
                                next(
                                    r["gas"]
                                    for r in rows
                                    if r["wave"] == wave and r["ok"] and r["op"] == x
                                ),
                            )
                        )
                if op == "cut":
                    require(m["used"] == old["used"] + m["n"])
                if op == "consume":
                    mask = m["consumed"] ^ old["consumed"]
                    require(mask > 0 and not mask & old["contested"])
                    artifact = next(
                        x["data"]["out"]["b"]["data"]["value"]
                        for x in logs("answered")
                        if x["who"] == who
                        and x["data"]["x"]["b"]["method"] == "archive.get"
                        and x["data"]["x"]["b"]["data"]["cycle"] == wave
                        and x["data"]["out"]["b"]["data"].get("value")
                    )
                    require(
                        h(artifact) == m["receipt"]
                        and h(artifact["g"]) == m["graph"]
                        and h(artifact["material"]) == m["material"]
                        and h(artifact["schedule"]) == m["schedule"]
                    )
                    validate(artifact, m)
                    expected = [
                        [x[f] for f in ["m", "start", "end", "i", "j"]]
                        for x in artifact["schedule"]["seq"]
                        if mask & (1 << x["i"])
                    ]
                    require(
                        load(d / "actors" / who / ("consumed-" + str(wave) + ".json"))
                        == dict(mask=mask, result=expected, receipt=m["receipt"])
                    )
                if op == "settle":
                    mask = m["paid"] ^ old["paid"]
                    n = mask.bit_count()
                    require(
                        mask == int.from_bytes(bytes.fromhex(v["args"][1]), "little")
                        and n
                        and old["consumed"] & mask == mask
                        and not old["paid"] & mask
                        and not old["contested"] & mask
                    )
                    head = mask & 1
                    schedule = {
                        ROLES[old["machine"]]: (142000 + m["premium"]) * n,
                        ROLES[old["scheduler"]]: 115000 * n,
                        ROLES[old["planner"]]: 36000 * n,
                        ROLES[9 + old["revision"]]: 82000 * n,
                        "watcher": 54000 * n + head * m["check_gas"],
                        "rescue": 45000 * n
                        + head * (m["rescue_gas"] + 15000 * m["recovered"]),
                        "vault": 32000 * n,
                        who: 55000 * n,
                    }
                    if m["recovered"] and head:
                        schedule["scheduler"] = 60000
                    require(
                        sum(schedule.values()) == m["expenditure"] - old["expenditure"]
                    )
                    require(m["income"] - old["income"] == m["price"] * n)
                    schedule["director"] = 25000 * n
                    cash.update(schedule)
                    income.update(schedule)
                    if m["paid"] == m["full"]:
                        sales.append(
                            dict(
                                cycle=wave,
                                n=m["n"],
                                pair=c["series"][wave]["pair"],
                                batch=c["series"][wave]["batch"],
                                latency=rec["ms"] - t0,
                                price=m["price"],
                                customer=ROLES[m["customer"]],
                                supplier=ROLES[m["machine"]],
                                languages=c["lang"][ROLES[m["customer"]]]
                                + "/"
                                + c["lang"][ROLES[m["machine"]]],
                                graph=graph,
                                artifact=artifact,
                            )
                        )
                require(
                    m["cash"] >= 3200000
                    and m["claim"] == 240000
                    and m["cash"] + m["costs"]
                    == 4000000 + m["income"] - m["expenditure"] - m["fuel"]
                )
                require(
                    sum(m["stock"])
                    + m["bars"]
                    + (m["allocated"] if not m["cut"] and m["stage"] == 2 else 0)
                    == 48
                )
                require(
                    m["slots"]
                    + m["used"]
                    + (m["booked"] if not m["cut"] and m["stage"] == 2 else 0)
                    == 64
                )
                stages.append(m)
            locked = (
                sum(m[key] for key in ("cash", "demand", "claim", "costs")) if m else 0
            )
            require(
                min(cash.values()) >= 0
                and sum(cash.values()) + sum(gas.values()) + locked == 100000000000
            )
            rows.append(
                dict(
                    v=last,
                    h=u["hash"],
                    wave=wave,
                    actor=who,
                    op=op,
                    gas=fee,
                    ok=v["success"],
                    refund=v["storage_refund"],
                    locked=locked,
                    ms=rec["ms"] if wave >= 0 else 0,
                    elapsed=rec["data"]["elapsed"] if wave >= 0 else 0,
                    allocations=schedule if op == "settle" and v["success"] else {},
                )
            )
    require(
        dict(cash) == load(d / "balances.json")
        and m["stage"] == 12
        and m["demand"] == m["costs"] == 0
    )
    for q in sales:
        actions = [r for r in rows if r["wave"] == q["cycle"]]
        q["gas"] = sum(r["gas"] for r in actions)
        q["tx"] = len(actions)
        q["releases"] = sum(r["op"] == "settle" and r["ok"] for r in actions)
        q["wait"] = next(
            x["ms"] - x["elapsed"] for x in actions if x["op"] == "settle" and x["ok"]
        ) - next(x["ms"] for x in actions if x["op"] == "consume")
    require(
        len(sales) == len(c["series"]) - 1 and sum(q["n"] for q in sales) == m["used"]
    )
    require(
        all(
            any(x[1] == op for x in bad)
            for op in (
                "allocate",
                "back",
                "book",
                "verify",
                "standby",
                "settle",
                "inspect",
            )
        )
    )
    require(sum(x[1] == "settle" for x in bad) == 2)
    require(any(x["paid"] == 2 and x["contested"] == 1 for x in stages))
    require(any(x["data"]["lost"] for x in logs("confirmed")))
    recon = load(d / "reconstruction.json")
    part = load(d / "partition.json")
    require(
        min(part["five"]) > max(part["four"])
        and not load(d / "consensus.json")["conflicts"]
    )
    require(
        len(recon["relationships"]) == 7
        and all(x["users"] == len(rows) for x in recon["relationships"])
    )
    result = dict(
        pin=c["pin"],
        transactions=len(rows),
        gas=sum(gas.values()),
        setup=setup,
        fees=fees,
        abort=bad,
        balances=cash,
        earnings=income,
        burn=gas,
        margin={n: income[n] - gas[n] for n in a},
        net=m["income"] - m["expenditure"] - gas["director"],
        orders=sales,
        partition=part,
        resources=resources,
        wire=sum(x["data"]["bytes"] for x in logs("answered")),
        dialogs=len(logs("answered")),
        states=stages,
        ledger=rows,
        final=m,
    )
    if (R / "checksums.sha256").exists() or (d / "audit.json").exists():
        require(load(d / "audit.json") == result)
    else:
        save(d / "audit.json", result)
    print(
        d.name,
        len(rows),
        result["gas"],
        m["used"],
        m["income"],
        result["net"],
        flush=True,
    )
    return result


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
