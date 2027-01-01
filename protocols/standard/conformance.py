"""Negative controls use retained test receipts. No live authorization path."""

import copy
from effects import *
from profile import (
    number,
    require,
    parse,
    digest,
    produce,
    consume,
    verify as verify_link,
)
from state23 import run
from channel import load
from cryptography.exceptions import InvalidSignature


def refuse(f, *args):
    try:
        f(*args)
    except (
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        InvalidSignature,
        IndexError,
    ):
        return
    raise AssertionError("expected rejection by " + f.__name__)


def vectors():
    from roles import serial

    key = lambda i: f"{i:064x}"
    r = dict(
        id=key(3),
        joined=True,
        retired=False,
        recovering=False,
        generation=1,
        credit=1000000,
        gross=0,
        open=0,
        role=1,
    )
    p = dict(r, id=key(4), role=2, ask=276218, expiry=2000)
    g = dict(
        root=r["id"],
        generation=1,
        agent=key(5),
        supplier=p["id"],
        accepted=True,
        revoked=False,
        used=0,
        limit=1000000,
        until=1900,
    )
    b = dict(keeper=key(6), price=114367, until=1950)
    m = dict(
        pin=key(1),
        people=[r, p],
        grants=[g],
        jobs=[],
        bids=[b],
        reserve=4000000,
        protected=240000,
        registrar=key(7),
        steward=key(8),
    )
    t = dict(
        pin=m["pin"],
        profile="ALink/23-candidate",
        publisher=key(2),
        version=31,
        sequence=1,
        expiry=1060,
        time=1000,
        root=r["id"],
        worker=g["agent"],
        seller=p["id"],
        price=p["ask"],
        a=35,
        b=55,
        lot=0,
        preferred=b["keeper"],
        fee=b["price"],
        id=serial(m["pin"], g["agent"], 0, ZERO, p["id"]),
    )
    return m, t


def test():
    m, t = vectors()
    e = agree(m, t)
    check(
        e["lock"] == 390585
        and e["rootLeft"] == 609415
        and sum(e["payout"]) + t["fee"] == 390585
    )
    for k in ["lock", "rootLeft", "gasMax", "groupLeft", "bond", "workerLeft"]:
        check(commit(dict(e, **{k: e[k] - 1})) != commit(e))
    for n in [0, 1, 2**53 - 1, 2**53, 2**53 + 1, 2**64 - 1]:
        check(number(str(n)) == n)
    for n in ["00", "01", "-1", "1e2", "1.0", "", str(2**64), " 0", False]:
        refuse(number, n)
    for line in ['{"n":1,"n":2}', "[NaN]", "[1.1]", " " * 262145]:
        refuse(strict, line)
    for line in ["[]", '{"n":1}', '["x", "y"]', "x" * 4097]:
        refuse(parse, line)
    count = 0

    def deny(a, b):
        nonlocal count
        refuse(effect, a, b)
        refuse(second, "preview", [a, b])
        count += 1

    for k, v in dict(
        pin="f" * 64,
        root=t["seller"],
        seller=t["root"],
        preferred=t["worker"],
        price=276219,
        fee=114366,
        expiry=1000,
        lot=6,
        id=t["pin"],
        profile="ALink/22-candidate",
        a=38,
        b=9,
        sequence=-1,
    ).items():
        deny(m, dict(t, **{k: v}))
    for group, i, field, bad in [
        ("people", 0, "credit", 390584),
        ("people", 0, "open", 2),
        ("people", 0, "retired", True),
        ("people", 0, "generation", 2),
        ("people", 1, "ask", 276219),
        ("people", 1, "expiry", 999),
        ("grants", 0, "accepted", False),
        ("grants", 0, "revoked", True),
        ("grants", 0, "limit", 390584),
        ("grants", 0, "until", 1020),
        ("bids", 0, "price", 111111),
    ]:
        a = copy.deepcopy(m)
        a[group][i][field] = bad
        deny(a, t)
    deny(dict(m, reserve=3200000), t)
    deny(dict(m, protected=239999), t)
    for n in [1, 1000, 10**12]:
        alt = copy.deepcopy(m)
        alt["people"][0].update(credit=1000000 + n, reputation=n, compute=n, replicas=n)
        check(agree(alt, t) == e)
        alt["grants"][0]["revoked"] = True
        deny(alt, t)
    for extra in (0, 1):
        a = copy.deepcopy(m)
        a["people"] += [
            dict(a["people"][0], id=f"{i:064x}", gross=gross)
            for i, gross in enumerate((1000000, 1000000, 609415 + extra), 100)
        ]
        if extra:
            deny(a, t)
        else:
            check(agree(a, t)["groupLeft"] == 0)
    check(consume("rail/1", "35.55", produce("rail/1", "35.55")) == 90)
    refuse(consume, "rail/1", "35.55", "01" * 90)
    refuse(produce, "rail/1", "25.75")
    refuse(produce, "unknown", "35.55")
    refuse(produce, "schedule/1", "1.1.1.1-" * 4 + "1.1.1.1")
    from custody import concurrency

    return dict(
        guard=concurrency(),
        model=run(),
        twoReaderRejections=count,
        publicVector=commit(e),
    )


def audit_switch(root):
    import tempfile, shutil
    from audit22 import replay

    d = next(root.glob("z-*"))
    c = load(d / "anchor.json")
    h = load(d / "handoff.json")
    v, before = proof(d, c, h["before"], False)
    e = agree(before, h["t"])
    check(commit(e) == h["commitment"])
    tx, m = proof(d, c, h["h"], False)
    check(
        (d / "proofs" / (h["h"] + ".bcs"))
        .read_bytes()[9:]
        .startswith(bytes.fromhex(raw(e)))
    )
    check(recover(e, before) == second("recover", [e, before]) == "unknown")
    check(recover(e, m) == second("recover", [e, m]) == "retained")
    check(
        tx["gas"] <= e["gasMax"] and v["version"] == h["t"]["version"] < tx["version"]
    )
    if not (d / "replacement.json").exists():
        return dict(result="open", version=tx["version"], lock=e["lock"], gas=tx["gas"])
    actual = load(d / "replacement.json")
    check(
        actual["effect"] == e
        and actual["proof"] == h["h"]
        and actual["resubmit"] is False
        and actual["unexported"] == [h["t"]["id"]]
    )
    changes = 0
    for name in [
        "price",
        "root",
        "worker",
        "supplier",
        "owner",
        "generation",
        "lot",
        "a",
        "b",
        "stage",
        "parent",
    ]:
        altered = copy.deepcopy(m)
        j = altered["jobs"][0]
        j[name] = j[name] + 1 if type(j[name]) == int else "f" * 64
        refuse(recover, e, altered)
        refuse(second, "recover", [e, altered])
        changes += 1
    for name in ["ceiling", "preferred"]:
        altered = copy.deepcopy(m)
        altered["covers"][0][name] = 1 if name == "ceiling" else "0" * 64
        refuse(recover, e, altered)
        refuse(second, "recover", [e, altered])
        changes += 1
    lib = Path(os.environ["V"]) / "blst.dylib"
    if (root / "started").exists():
        report = replay(d, lib)
    else:
        with tempfile.TemporaryDirectory() as scratch:
            x = shutil.copytree(d, Path(scratch) / "copy")
            (x.parent / "started").write_text(digest(load(x / "reveal.json")["seed"]))
            report = replay(x, lib)
            report["seedNote"] = (
                "reconstructed in disposable copy after trial, no preregistration"
            )
    check(report["escrow"] == report["contingent"] == report["conflicts"] == 0)
    check(report["paid"] + report["refunds"] == 1)
    check(
        report["cash"]
        + report["vault"]
        + report["reserve"]
        + report["bonds"]
        + report["protected"]
        + report["gas"]
        == report["supply"]
    )
    terminal = []
    for a in report["versions"]:
        if a["op"] in ("resolve", "refund", "collect", "consume"):
            proof_tx, end = proof(d, c, a["tx"][2:], False)
            s = recover(e, end)
            check(s == second("recover", [e, end]) and s in ("refunded", "paid"))
            terminal.append([a["op"], a["version"], s])
    check(len(terminal) >= 1)
    return dict(
        result=s,
        version=tx["version"],
        lock=e["lock"],
        terminal=terminal,
        gas=tx["gas"],
        negativeBindings=changes,
        total=report["supply"],
        escrow=report["escrow"],
        claims=report["contingent"],
    )


if __name__ == "__main__":
    print(json.dumps(test() if len(sys.argv) == 1 else audit_switch(Path(sys.argv[1]))))
