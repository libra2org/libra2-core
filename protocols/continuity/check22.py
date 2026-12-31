"""Public controls and private transfer test, completely offline."""

import json, sys, os, subprocess as sp, shutil, tempfile, hashlib
from pathlib import Path
from study22 import R, V, HERE, check, put, sha
from model22 import test as accounting
from roles import CLIENTS, ACTORS, ROUTES, PRIMES, KEEPERS, LIMIT, ZERO
from alternatives import local, validate
from audit22 import runpath, load, decode, readproof, publication
from portable import verify
from cryptography.exceptions import InvalidSignature


def refused(fn):
    try:
        fn()
    except (ValueError, InvalidSignature, OverflowError):
        return
    raise ValueError("expected refusal")


def authorize(grants, gross, group, active, amount, wealth):
    permitted = (
        0 < amount
        and grants < 6
        and gross + amount <= LIMIT
        and group + amount <= 3 * LIMIT
        and active < 2
    )
    return permitted, permitted and amount <= wealth


def allocated(amounts, limits, group):
    check(set(amounts) == set(limits))
    return (
        all(0 <= v <= limits[k] for k, v in amounts.items())
        and sum(amounts.values()) <= group
    )


def crossing(good, loss):
    if good == loss:
        return None
    p = -good / (loss - good)
    return p if 0 <= p <= 1 else None


def conformance():
    accounting()
    check(
        len(set(ACTORS)) == len(ACTORS) <= 32 and not any(n in ROUTES for n in KEEPERS)
    )
    check(allocated(dict(a=200000, b=60000), dict(a=200000, b=60000), 260000))
    check(not allocated(dict(a=200000, b=60000), dict(a=200001, b=59999), 260000))
    check(not allocated(dict(a=200000, b=60000), dict(a=200000, b=60000), 259999))
    for count in range(8):
        for cash in (0, 259999, 260000, 100000000):
            ok, funds = authorize(count, 740000, 2740000, 1, 260000, cash)
            check(ok == (count < 6) and funds == (ok and cash >= 260000))
            check(not authorize(count, 740000, 2740001, 1, 260000, cash)[0])
    check(
        crossing(-5, 5) == 0.5 and crossing(-5, -3) is None and crossing(2, 2) is None
    )
    v = load(HERE / "vector.json")
    for op, line in v["proofs"].items():
        validate(line, op, v["terms"], v["keys"])
        for i in range(8):
            t = list(v["terms"])
            t[i] = "other"
            refused(lambda: validate(line, op, t, v["keys"]))
        refused(lambda: validate(line[:-2] + "gg", op, v["terms"], v["keys"]))
    refused(lambda: local(dict(a=55, b=38)))
    check(len(local(dict(a=52, b=40))) == 184)
    print(
        "Mandate, split funding, four bilateral signatures, field substitution and dimension controls passed"
    )


def export():
    target = R / "transfer"
    target.mkdir()
    root = runpath(R / "native/last")
    for f in ("pin.json", "deployment.json", "package.json"):
        shutil.copyfile(root / f, target / f)
    (target / "proofs").mkdir()
    anchor = load(root / "anchor.json")
    record = load(root / "verified-users.json")
    hashes = []
    for v in record:
        if v["function"] not in (
            "publish_package_txn",
            "backed",
            "deliver",
            "resolve",
            "collect",
        ):
            continue
        name = v["hash"].removeprefix("0x")
        hashes.append(name)
        p = "proofs/" + name + ".bcs"
        shutil.copyfile(root / p, target / p)
    check(len(hashes) == 5)
    put(
        R / "retained-anchor.json",
        dict(
            pin=anchor["pin"],
            waypoint=anchor["waypoint"],
            publisher=anchor["addresses"]["publisher"],
            payload=anchor["payload"],
            hashes=hashes,
        ),
    )
    transfer(target, R / "retained-anchor.json")


def transfer(root, record):
    c = load(record)
    seq = []
    for h, method in zip(
        c["hashes"],
        ("publish_package_txn", "backed", "deliver", "resolve", "collect"),
        strict=True,
    ):
        tx = readproof(root, c["pin"], c["waypoint"], h)
        check(tx["success"] and tx["function"] == method)
        if method == "publish_package_txn":
            check(
                tx["args"] == publication(root / "package.json", c["payload"])
                and tx["payer"] == c["publisher"]
            )
            continue
        p = (root / "proofs" / (h + ".bcs")).read_bytes()
        args = [p, c["waypoint"], h, c["pin"], c["publisher"], V / "blst.dylib"]
        other = verify(*args)
        check(
            other["market"] == tx["market"]
            and other["version"] == tx["version"]
            and other["sender"] == tx["payer"]
        )
        state = decode(other["market"])
        (job,) = state["jobs"]
        (cover,) = state["covers"]
        seq.append((tx, job, cover, state))
    check(
        [j["state"] for _, j, _, _ in seq] == [1, 2, 4, 4]
        and len({j["id"] for _, j, _, _ in seq}) == 1
    )
    first, delivery, close, draw = seq
    check(
        first[0]["payer"] == first[1]["worker"]
        and first[3]["contingent"] == first[2]["ceiling"] > 0
    )
    check(
        delivery[0]["payer"] == delivery[1]["supplier"]
        and close[2]["closed"] >= delivery[1]["review"]
    )
    check(close[2]["winner"] == close[0]["payer"] == draw[0]["payer"])
    (claim,) = [b for b in draw[3]["bids"] if b["keeper"] == draw[0]["payer"]]
    check(
        claim["drawn"] == claim["earned"] == first[2]["ceiling"]
        and draw[3]["contingent"] == draw[3]["escrow"] == 0
    )
    print(
        json.dumps(
            dict(
                invoice=first[1]["id"],
                versions=[x[0]["version"] for x in seq],
                paid=claim["drawn"],
            )
        )
    )


def kit(profile):
    out = R / profile
    out.mkdir()
    files = (
        ("OPERATORS.md", "inventory.json")
        if profile == "operators"
        else (
            "ALINK.md",
            "packet.json",
            "vector.json",
            "peer.go",
            "ledger22.py",
            "workshop/Move.toml",
            "workshop/sources/industry.move",
        )
    )
    for f in files:
        (out / f).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(HERE / f, out / f)
    if profile == "packet":
        shutil.copyfile(HERE.parent / "stranger/portable.py", out / "portable.py")
    put(
        out / "digests.json",
        {str(f.relative_to(out)): sha(f) for f in out.rglob("*") if f.is_file()},
    )
    print(profile, sha(out / "digests.json"))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "conformance":
        conformance()
    elif cmd == "export":
        export()
    elif cmd == "transfer":
        transfer(Path(sys.argv[2]), Path(sys.argv[3]))
    elif cmd in ("packet", "operators"):
        kit(cmd)
    else:
        raise ValueError(cmd)
