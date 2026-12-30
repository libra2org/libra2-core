"""Read-only reconstruction of every purse, open liability, fee and native balance."""

from collections import Counter
from pathlib import Path
import concurrent.futures as cf
import json, sys, os
import portable
from channel import load, require, save, digest
from native19 import readproof, short


def decode(raw):
    b = memoryview(bytes.fromhex(raw))

    def take(n):
        nonlocal b
        require(n <= len(b))
        x = b[:n]
        b = b[n:]
        return x

    def num(n=8):
        return int.from_bytes(take(n), "little")

    def key():
        return take(32).hex()

    def vec():
        require(num(1) == 32)
        return key()

    def other():
        return {
            k: num()
            for k in (
                "vault",
                "reserve",
                "claim",
                "bonds",
                "escrow",
                "allocated",
                "charges",
            )
        }

    pin, charter, reg, steward = vec(), vec(), key(), key()
    entries = {}
    length = num(1)
    require(length <= 20)
    for _ in range(length):
        who = key()
        require(who not in entries)
        entries[who] = dict(
            key=vec(),
            role=num(),
            generation=num(),
            active=num(1),
            pending=num(1),
            credit=num(),
            until=num(),
            granted=num(),
        )
    jobs = {}
    length = num(1)
    require(length <= 64)
    for _ in range(length):
        i = vec()
        require(i not in jobs)
        j = jobs[i] = dict(payer=key(), seller=key(), terms=vec())
        for k in (
            "service",
            "a",
            "b",
            "price",
            "expires",
            "code",
            "state",
            "buyer_generation",
            "seller_generation",
        ):
            j[k] = num()
        require(
            j["state"] in range(1, 6)
            and 120000 <= j["price"] <= 650000
            and j["seller"] != j["payer"]
        )
        if j["state"] in (2, 3, 5):
            require(j["code"] == (1 if j["a"] + j["b"] <= 98 else 2))
    funds = other()
    require(not b)
    return dict(
        pin=pin,
        charter=charter,
        reg=reg,
        steward=steward,
        members=entries,
        jobs=jobs,
        **funds,
    )


def reconstruct(root):
    c = load(root / "anchor.json")
    addr = {k: short(v) for k, v in c["addresses"].items()}
    files = sorted((root / "proofs").glob("*.bcs"))

    def read(f):
        return readproof(root, c["pin"], c["waypoint"], f.stem)

    with cf.ThreadPoolExecutor(3) as pool:
        items = sorted(pool.map(read, files), key=lambda v: v["version"])
    db = load(root / "verified-users.json")
    require([r["tx_hash"] for r in items] == [x["hash"] for x in db])
    credit, gas, seq = Counter(), Counter(), Counter()
    cash = Counter({addr["seed"]: 100_000_000_000})
    checked = 0
    reserve = 0
    m = None
    prior = {}
    for v in items:
        who = v["payer"]
        op = v["function"]
        args = v["args"]
        require(seq[who] == v["sequence"])
        seq[who] += 1
        gas[who] += v["gas"]
        cash[who] -= v["gas"]
        if v["success"]:
            if op == "transfer":
                require(who == addr["seed"] and len(args) == 2)
                n = int.from_bytes(bytes.fromhex(args[1]), "little")
                cash[who] -= n
                cash[args[0]] += n
            elif op == "publish_package_txn":
                require(who == addr["publisher"] and not m)
            else:
                require(
                    short(v["module"].split("::")[0]) == addr["publisher"]
                    and v["module"].endswith("::lot")
                )
                h = v["tx_hash"][2:]
                raw = (root / "proofs" / (h + ".bcs")).read_bytes()
                receipt = portable.verify(
                    raw,
                    c["waypoint"],
                    h,
                    c["pin"],
                    addr["publisher"],
                    os.environ["V"] + "/blst.dylib",
                )
                for key, expected in dict(
                    method=op,
                    market=v["market"],
                    sender=who,
                    sequence=v["sequence"],
                    version=v["version"],
                    args=args,
                    netFee=v["gas"],
                ).items():
                    require(
                        receipt[key] == expected, "independent proof mismatch: " + key
                    )
                checked += 1
                m = decode(v["market"])
                require(
                    (m["pin"], m["charter"], m["reg"], m["steward"])
                    == (c["pin"], c["charter"], addr["registry"], addr["steward"])
                )
                require(args[0] == "20" + c["pin"])
                if op == "form":
                    require(who == addr["publisher"] and not reserve)
                    cash[who] -= 4240000
                    reserve = 4240000
                elif op == "permit":
                    require(who == m["reg"])
                    allowance = c.get("feeEndowment", 2000000)
                    require(allowance in (2000000, 3500000))
                    cash[who] -= allowance
                    cash[args[1][2:]] += allowance
                elif op == "grant":
                    n = int.from_bytes(bytes.fromhex(args[2]), "little")
                    require(who == m["steward"])
                    cash[who] -= n
                    credit[args[1][2:]] += n
                elif op == "withdraw":
                    n = int.from_bytes(bytes.fromhex(args[1]), "little")
                    cash[who] += n
                    credit[who] -= n
                elif op in ("order", "consume", "refund", "deliver", "hold", "resolve"):
                    k = args[1][2:]
                    j = m["jobs"][k]
                    a, b = j["payer"], j["seller"]
                    amount = j["price"]
                    transitions = {
                        "order": (0, 1),
                        "deliver": (1, 2),
                        "consume": (2, 3),
                        "refund": (1, 4),
                        "hold": (2, 5),
                        "resolve": (5, 2),
                    }
                    require(
                        (prior.get(k, {}).get("state", 0), j["state"])
                        == transitions[op]
                    )
                    if op == "order":
                        require(who == a and credit[a] >= amount)
                        credit[a] -= amount
                    if op == "refund":
                        credit[a] += amount
                    if op == "consume":
                        require(who == a)
                        credit[b] += amount - 10000
                        for recipient in (m["reg"], m["steward"]):
                            cash[recipient] += 5000
                    if op == "deliver":
                        require(who == b)
                else:
                    require(op in ("join", "rotate", "leave", "suspend"))
                for k, j in prior.items():
                    if j["state"] in (3, 4):
                        require(j == m["jobs"][k])
                prior = m["jobs"]
                require(
                    all(x["credit"] == credit[p] >= 0 for p, x in m["members"].items())
                )
                opened = [
                    x["price"] for x in prior.values() if x["state"] not in (3, 4)
                ]
                require(
                    sum(opened) == m["escrow"]
                    and m["bonds"] == sum(x // 8 for x in opened)
                )
                require(
                    m["reserve"] >= 3200000
                    and m["claim"] == 240000
                    and m["bonds"] + m["reserve"] == 4000000
                )
                require(m["vault"] == sum(credit.values()) + m["escrow"])
        require(min(cash.values()) >= 0)
        require(
            sum(cash.values()) + sum(gas.values()) + reserve + (m["vault"] if m else 0)
            == 100000000000
        )
    require(m and cash == Counter(load(root / "balances.json")), "native balance")
    paid = [v for v in prior.values() if v["state"] == 3]
    return dict(
        independent=checked,
        finalCash=dict(cash),
        claims=prior,
        pin=c["pin"],
        kind=c["kind"],
        tx=len(items),
        paid=len(paid),
        gas=sum(gas.values()),
        reserve=m["reserve"],
        restricted=m["claim"],
        escrow=m["escrow"],
        supply=100000000000,
        members=len(m["members"]),
        fees=m["charges"],
        credit=dict(credit),
        gasByPayer=dict(gas),
        sales=dict(Counter(v["seller"] for v in paid)),
        buyers=dict(Counter(v["payer"] for v in paid)),
        aborted=sum(not x["success"] for x in items),
        gross=sum(v["price"] for v in paid),
    )


if __name__ == "__main__":
    import os

    root = Path(os.environ["R"])
    for name in (root / "campaigns").read_text().splitlines():
        require((root / name).resolve().parent == root.resolve())
        print(json.dumps(reconstruct(root / name)))
