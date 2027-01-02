"""Typed ALink/23 candidate. No input here can initiate a signature."""

import hashlib, json, sys, os, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "continuity"))
from ledger22 import decode
from roles import serial, ZERO, check
from native19 import readproof
from portable import verify


def strict(s):
    def obj(xs):
        d = dict(xs)
        check(len(xs) == len(d), "duplicate key")
        return d

    def fail(x):
        raise ValueError("integer required")

    check(len(s) <= 262144)
    return json.loads(s, object_pairs_hook=obj, parse_float=fail, parse_constant=fail)


def wire(v):
    return json.dumps(v, separators=(",", ":"), sort_keys=True, ensure_ascii=True)


def commit(v):
    return hashlib.sha256(b"ALink/23-candidate\x00" + wire(v).encode()).hexdigest()


def one(rows, key, val):
    (r,) = [i for i in rows if i[key] == val]
    return r


def proof(root, c, h, live=True):
    check(len(h) == 64 and bytes.fromhex(h).hex() == h, "digest")
    f = root / "proofs" / (h + ".bcs")
    if f.exists():
        check(0 < f.stat().st_size <= 4 * 1024**2)
    v = readproof(root, c["pin"], c["waypoint"], h, live)
    pk = c["addresses"]["publisher"]
    check(v["success"] and v["module"] == pk + "::lot")
    z = verify(
        f.read_bytes(),
        c["waypoint"],
        h,
        c["pin"],
        pk,
        Path(os.environ["V"]) / "blst.dylib",
    )
    for a, b in [
        ("payer", "sender"),
        ("sequence", "sequence"),
        ("version", "version"),
        ("function", "method"),
        ("market", "market"),
        ("gas", "netFee"),
        ("args", "args"),
    ]:
        check(v[a] == z[b], a)
    m = decode(v["market"])
    check(
        wire(second("market", [v["market"]])) == wire(m), "independent Market decoding"
    )
    check(m["pin"] == c["pin"])
    return v, m


def effect(m, t):
    check(
        set(t)
        == set(
            "profile pin publisher version sequence expiry time root worker seller price a b lot preferred fee id".split()
        )
    )
    check(
        t["profile"] == "ALink/23-candidate"
        and m["pin"] == t["pin"]
        and len(m["jobs"]) < 96
    )
    for k in "version sequence expiry time price a b lot fee".split():
        check(type(t[k]) is int and 0 <= t[k] < 2**64, k)
    for k in "pin publisher root worker seller preferred id".split():
        check(len(t[k]) == 64 and bytes.fromhex(t[k]).hex() == t[k] and t[k] != ZERO, k)
    g = one(m["grants"], "agent", t["worker"])
    r = one(m["people"], "id", t["root"])
    p = one(m["people"], "id", t["seller"])
    b = one(m["bids"], "keeper", t["preferred"])
    check(
        g["root"] == r["id"]
        and g["supplier"] == p["id"]
        and g["accepted"]
        and not g["revoked"]
        and g["generation"] == r["generation"]
    )
    check(all(i["joined"] and not i["retired"] and not i["recovering"] for i in (r, p)))
    check(
        r["role"] == 1
        and p["role"] == 2
        and p["ask"] == t["price"]
        and b["price"] == t["fee"]
    )
    check(
        t["time"]
        < t["expiry"]
        <= min(g["until"], b["until"], p["expiry"], t["time"] + 180)
    )
    check(120000 <= t["price"] <= 450000 and 0 < t["fee"] <= 200000)
    check(min(t["a"], t["b"]) >= 10 and t["a"] + t["b"] <= 92 and t["lot"] < 6)
    check(t["id"] == serial(t["pin"], t["worker"], t["lot"], ZERO, t["seller"]))
    check(
        not any(
            j["id"] == t["id"]
            or (
                j["owner"] == r["id"]
                and j["stage"] == 1
                and j["lot"] == t["lot"]
                and (j["state"] != 5 or j["review"])
            )
            for j in m["jobs"]
        )
    )
    total = t["price"] + t["fee"]
    parent = 3000000 - sum(x["gross"] for x in m["people"]) - total
    check(sum(j["supplier"] == p["id"] and j["state"] < 4 for j in m["jobs"]) < 3)
    check(
        r["open"] < 2
        and parent >= 0
        and total <= min(g["limit"] - g["used"], r["credit"], 1000000 - r["gross"])
    )
    check(m["reserve"] >= 3200000 + t["price"] // 8 and m["protected"] == 240000)
    args = [t[k] for k in "pin id seller price a b preferred".split()] + [
        6 * t["fee"] + t["lot"]
    ]
    return dict(
        terms=t,
        chain=4,
        entry=t["publisher"] + "::lot::backed",
        args=args,
        lock=total,
        gasMax=1000000,
        rootLeft=1000000 - r["gross"] - total,
        groupLeft=parent,
        workerLeft=g["limit"] - g["used"] - total,
        generation=r["generation"],
        payout=[t["price"] - 40000, 30000, 10000],
        offices=[m["registrar"], m["steward"]],
        bond=t["price"] // 8,
        deliverySeconds=40,
        reviewSeconds=18,
        prioritySeconds=12,
    )


def raw(e):
    t = e["terms"]

    def u(n):
        return n.to_bytes(8, "little")

    def vec(x):
        return bytes([len(x)]) + x

    return (
        bytes.fromhex(t["worker"])
        + u(t["sequence"])
        + b"\x02"
        + bytes.fromhex(t["publisher"])
        + vec(b"lot")
        + vec(b"backed")
        + b"\0\x08"
        + b"".join(
            vec(u(x) if type(x) == int else vec(bytes.fromhex(x))) for x in e["args"]
        )
        + u(10000)
        + u(100)
        + u(t["expiry"])
        + b"\4"
    ).hex()


def second(op, x):
    p = subprocess.run(
        [os.environ["NODE"], HERE / "reader.mjs", op],
        input=wire(x),
        text=True,
        capture_output=True,
        timeout=8,
    )
    check(p.returncode == 0, p.stderr[-480:])
    return strict(p.stdout)


def agree(m, t):
    e = effect(m, t)
    js = second("preview", [m, t])
    check(wire(js) == wire([e, raw(e)]), "effect mismatch")
    return e


def recover(e, m):
    t = e["terms"]
    check(m["pin"] == t["pin"])
    for i, j in enumerate(m["jobs"]):
        if j["id"] != t["id"]:
            continue
        check(
            all(j[k] == t[k] for k in ["root", "worker", "price", "a", "b", "lot"])
            and j["supplier"] == t["seller"]
            and j["generation"] == e["generation"]
            and j["stage"] == 1
            and j["parent"] == ZERO
            and j["owner"] == t["root"]
        )
        c = m["covers"][i]
        check(c["preferred"] == t["preferred"] and c["ceiling"] == t["fee"])
        return {
            1: "retained",
            2: "verify-delivery",
            3: "resolve",
            4: "paid",
            5: "refunded",
        }[j["state"]]
    return "unknown"
