"""Offline AgentWallet 6 reconciliation. No signing secrets, REST reads or model decisions."""

from evidence import *
from collections import Counter
from statistics import mean

R = Path(os.environ["R"])


def postings(m):
    locked = sum(j["payment"] + j["costs"] for j in m["jobs"])
    return dict(
        cash=m["cash"],
        protected=m["reserve"],
        available=m["cash"] - m["reserve"],
        escrow=locked,
        standby=m["standby"],
        uncertain=m["uncertain"],
        revenue=m["revenue"],
        spent=m["spent"],
        remaining=sum(s["remaining"] for s in m["stock"]),
        receivable=sum(j["price"] for j in m["jobs"] if j["used"] and j["stage"] == 6),
    )


def ledger(d):
    c = load(d / "config.json")
    require(
        c["charter"] == digest(c["rules"])
        and c["addresses"] == c["rules"]["addresses"]
        and c["keys"] == c["rules"]["keys"]
    )
    require(
        load(d / "pin.json") == c["pin"]
        and c["waypoint"] == load(d / "deployment.json")["anchor"]["waypoint"]
    )
    users = load(d / "verified-users.json")
    seq = Counter()
    cash = Counter(seed=100000000000)
    gas = Counter()
    index = {a[2:]: n for n, a in c["addresses"].items()}
    m = None
    last = -1
    history = []
    timeline = []
    txs = []
    wins = []
    aborts = []
    memory = []
    for p, u in zip(records(d), users, strict=True):
        r, v = replay(d, c, p)
        who = r["role"]
        f = r["function"]
        require(
            r["state"] == v.get("state")
            and v["version"] > last
            and seq[who] == v["sequence"]
        )
        require(
            all(
                r[k] == u[k]
                for k in (
                    "sender",
                    "args",
                    "version",
                    "success",
                    "hash",
                    "function",
                    "gas",
                    "refund",
                    "sequence",
                )
            )
        )
        last = v["version"]
        seq[who] += 1
        gas[who] += v["gas"]
        cash[who] -= v["gas"]
        if who == "seed":
            require(
                f == "transfer"
                and int.from_bytes(bytes.fromhex(r["args"][1]), "little") == 80000000
                and r["success"]
            )
            cash[who] -= 80000000
            cash[index[r["args"][0]]] += 80000000
        elif f == "publish_package_txn":
            require(who == "publisher" and r["success"])
        elif not v["success"]:
            aborts.append([who, f, v["execution"]])
        else:
            old = m
            m = v["state"]
            if old:
                require(m["generation"] == old["generation"] + int(f == "claim"))
                require(m["uncertain"] >= old["uncertain"])
                require(
                    old["manager"] == m["manager"]
                    or (
                        f == "claim"
                        and old["votes"] == 3
                        and old["mode"] == 3
                        and r["sender"] == m["manager"]
                    )
                )
            if f == "form":
                require(who == "publisher" and old is None)
                cash[who] -= 4000000
            if f == "demand":
                cash[who] -= m["jobs"][-1]["max_price"]
            if f == "record":
                cash["store"] += 50000
            if f == "claim":
                wins.append(who)
            if f == "settle":
                j = m["jobs"][-1]
                require(old["jobs"][-1]["used"] and j["stage"] == 7)
                cash[index[j["client"]]] += j["max_price"] - j["price"]
                cash[ROLES[10 + j["source"]]] += j["unit"] * j["pieces"]
                cash[ROLES[13 + j["reviewer"]]] += j["fee"]
            timeline.append([last, digest(m)])
            history.append(
                dict(
                    version=last,
                    op=f,
                    generation=m["generation"],
                    mode=m["mode"],
                    **postings(m)
                )
            )
            memory.append(
                dict(
                    version=last,
                    deployment=c["pin"],
                    source=r["sender"],
                    provenance=r["hash"],
                    revision=m["generation"],
                    classification="certified",
                    access="lab operators",
                    retain="through liability discharge and audit",
                    sections=dict(
                        constitution=[m["charter"], m["manager"], m["votes"]],
                        finance=postings(m),
                        operations=m["stock"],
                        commerce=[j["request"] for j in m["jobs"]],
                        verification=[j["evidence"] for j in m["jobs"]],
                    ),
                )
            )
        vault = (
            0
            if not m
            else sum(postings(m)[k] for k in ("cash", "standby", "uncertain", "escrow"))
        )
        require(
            min(cash.values()) >= 0
            and sum(cash.values()) + sum(gas.values()) + vault == 100000000000
        )
        txs.append(
            {
                k: r[k]
                for k in (
                    "role",
                    "function",
                    "success",
                    "version",
                    "ms",
                    "proof_ms",
                    "gas",
                    "saved",
                    "epoch",
                )
            }
        )
    require(
        dict(cash) == load(d / "balances.json"),
        [
            (k, cash[k] - v)
            for k, v in load(d / "balances.json").items()
            if cash[k] != v
        ],
    )
    archive = d / "archive"
    require(load(archive / "observer/observed.json") == timeline)
    events = load(d / "events.json")
    erased = {e["actor"]: e["seconds"] for e in events if e.get("erased")}
    require(set(erased) == set("driver founder coordinator primary gateway".split()))
    for n in ("east", "west", "third", "fourth"):
        x = load(archive / n / "reconstructed.json")
        require([x["revision"], x["state"]] in timeline and x["liability"] == 240000)
    require(wins[0] in ("east", "west") and wins[1:] == ["third", "fourth"])
    rejected = [(who, f) for who, f, _ in aborts]
    for pair in [
        ("founder", "retain"),
        ("founder", "quarantine"),
        ("store", "settle"),
        ("challenger", "challenge"),
        ("east" if wins[0] == "west" else "west", "claim"),
    ]:
        require(pair in rejected, pair)
    require(
        m["mode"] == [7, 5, 3][c["index"]] and m["decision"] == [4, 2, 1][c["index"]]
    )
    if m["mode"] == 7:
        require(("council0", "dissolve") in rejected)
    if m["mode"] == 3:
        require(("fourth", "claim") in rejected)
    require(
        len(m["jobs"]) == 3 and all(j["stage"] == 7 and j["used"] for j in m["jobs"])
    )
    j = m["jobs"][-1]
    require(
        j["generation"] == 2
        and j["source"] > 0
        and j["reviewer"] == 2
        and j["opinion"] == 0
        and j["correction"] == 1
        and j["durations"] != j["solution"]
    )
    parts = lambda q: [q // 10000, q // 100 % 100, q % 100]
    require(sorted(parts(j["durations"])) == parts(j["solution"]))
    require(j["unit"] * j["pieces"] + j["fee"] > 800000)
    scan = load(archive / "store/found.json")
    require(
        "hash" not in scan["ticket"]
        and any(
            u["hash"] == scan["result"] and u["function"] == "settle" and u["success"]
            for u in users
        )
    )
    packets = {}
    for p in archive.glob("*/m-*.json"):
        a = load(p)
        packet = a["packet"]
        msg = dict(packet["body"])
        msg.pop("value")
        n = p.parent.name
        require(
            p.name == "m-" + msg["id"] + ".json"
            and digest(a["context"]) == msg["reference"]
        )
        packets[n, msg["id"]] = verify(c, n, msg, packet)
        memory.append(
            dict(
                deployment=c["pin"],
                source=n,
                revision=msg["id"],
                provenance=digest(packet),
                classification="signed assertion",
                created=a["at"],
                access="lab operators",
                retain="audit",
                section="commerce",
            )
        )
    for i, job in enumerate(m["jobs"]):
        buyer = "client" + str(i)
        require(
            digest(load(archive / buyer / "m-rfp.json")["context"]) == job["request"]
        )
        require(
            packets[buyer, "used"] > 0 and packets[buyer, "buy"] == job["source"] + 1
        )
        for vendor in ROLES[10:13]:
            require((vendor, "bid" + str(i)) in packets)
    require(packets["mill", "bid2"] == 0)
    p = load(d / "partition.json")
    require(min(p["five"]) > max(p["four"]))
    database = load(d / "reconstruction.json")["relationships"]
    require(len(database) == 7 and all(x["users"] == len(users) for x in database))

    def matches(op):
        return [x for x in txs if x["function"] == op and x["success"]]

    elapsed = lambda op, i, other, k: round(
        (matches(op)[i]["saved"] - matches(other)[k]["saved"]) / 1e6
    )
    memory.append(
        dict(
            deployment=c["pin"],
            source="audit",
            revision=last,
            provenance=digest(timeline),
            classification="estimate",
            access="lab",
            retain="study",
            section="experience",
            primaryUnavailable=True,
            recoveryMs=p["ms"],
        )
    )
    business = m["revenue"] - m["spent"]
    return dict(
        name=d.name,
        pin=c["pin"],
        opening=history[0],
        closing=history[-1],
        history=history,
        txs=txs,
        claims=wins,
        aborts=aborts,
        memory=memory,
        database=database,
        disappearance=erased,
        partition=p,
        collectionMs=elapsed("settle", 2, "claim", 0),
        challengeMs=elapsed("challenge", 0, "review", 2),
        lockMs=[elapsed("settle", i, "demand", i) for i in range(3)],
        gas=dict(gas),
        totalGas=sum(gas.values()),
        netAfterGas=business - sum(gas.values()),
        operating=business,
        receipts=m["jobs"],
        standby=m["continuity_paid"],
        verification={n: cash[n] - 80000000 for n in ROLES[13:16]},
        stock=dict(
            issued=m["issued"],
            output=m["output"],
            scrap=m["loss"],
            damaged=m["damaged"],
            remaining=[s["remaining"] for s in m["stock"]],
        ),
        combinations=[
            [c["lang"][a], c["lang"][b]] for a in ROLES[7:10] for b in ROLES[10:13]
        ],
        channels=len(packets),
        roleLanguages=c["lang"],
    )


def report():
    names = (R / "campaigns").read_text().splitlines()
    require(names and len(names) == len(set(names)))
    rows = [ledger(R / n) for n in names]
    require(len({x["pin"] for x in rows}) == len(rows))
    for r in rows:
        print(r["name"], r["closing"], r["claims"], r["netAfterGas"])
    return rows


if __name__ == "__main__":
    rows = report()
    if (R / "checksums.sha256").exists():
        require(load(R / "audit.json") == rows)
    else:
        save(R / "audit.json", rows)
