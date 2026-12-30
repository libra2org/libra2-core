"""Read-only proof replay with no live RPC, key material or node database."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from cases import ACTORS, plan
from ledger import apply, decode, invariants, SUPPLY
from portable import ok, verify
from native19 import readproof
from channel import load

HERE = Path(__file__).resolve().parent


def vector(value):
    raw = bytes.fromhex(value.removeprefix("0x"))
    n = len(raw)
    prefix = bytearray()
    while n >= 128:
        prefix.append(n % 128 + 128)
        n >>= 7
    prefix.append(n)
    return (prefix + raw).hex()


def encode(x):
    return x.to_bytes(8, "little").hex() if type(x) is int else vector(x)


def publication(path, digest):
    raw = path.read_bytes()
    ok(hashlib.sha256(raw).hexdigest() == digest)
    meta, code = [entry["value"] for entry in json.loads(raw)["args"]]
    ok(len(code) == 1)
    return [vector(meta), "01" + vector(code[0])]


def check_entry(call, v, a, anchor):
    ok(v["payer"] == a[call["who"]] and v["function"] == call["fn"])
    ok(v["module"] == a["publisher"] + "::lot")
    ok(v["args"] == [encode(x) for x in [anchor["pin"], *call["args"]]], "intent")
    ok(v["success"] == (call["abort"] == 0))
    if call["abort"]:
        ok(
            v["execution"]
            == "MoveAbort { location: "
            + a["publisher"]
            + "::lot, code: "
            + str(call["abort"])
            + ", info: None }",
            "abort location or code",
        )


def independent(path, anchor, v, library):
    raw = path.read_bytes()
    args = [
        raw,
        anchor["waypoint"],
        v["tx_hash"][2:],
        anchor["pin"],
        anchor["addresses"]["publisher"],
        library,
    ]
    proof = verify(*args)
    for k, want in dict(
        method=v["function"],
        market=v["market"],
        sender=v["payer"],
        sequence=v["sequence"],
        version=v["version"],
        args=v["args"],
        netFee=v["gas"],
    ).items():
        ok(proof[k] == want, "second reader " + k)
    return args


def controls(args):
    tests = []
    for i, name in enumerate(
        (
            "truncation",
            "wrong waypoint",
            "wrong transaction",
            "wrong deployment",
            "wrong publisher",
        )
    ):
        altered = args.copy()
        val = args[i]
        altered[i] = val[:-1] if i == 0 else val[:-1] + ("1" if val[-1] == "0" else "0")
        try:
            verify(*altered)
        except ValueError:
            tests.append(name)
        else:
            raise ValueError("accepted " + name)
    return tests


def replay(root, library):
    c = load(root / "anchor.json")
    ok(c["pin"] == load(root / "pin.json") and c["kind"] == "constitution")
    ok(
        c["source"]
        == hashlib.sha256(
            (HERE / "workshop/sources/constitution.move").read_bytes()
        ).hexdigest(),
        "source",
    )
    a = c["addresses"]
    ok(set(a) == set(ACTORS) | {"seed"} and len(set(a.values())) == len(a))
    ok(all(re.fullmatch("[0-9a-f]{64}", key) for key in a.values()))
    cases = plan(c)
    steps = load(root / "trace.json")
    ok(list(cases) == [r["label"] for r in steps])
    order = sorted(steps, key=lambda r: r["version"])
    labels = [r["label"] for r in order]
    i = labels.index("first")
    if labels.index("second") == i - 1:
        labels[i - 1 : i + 1] = ["first", "second"]
    ok(labels == list(cases), "schedule")
    users = load(root / "verified-users.json")
    ok(len(users) == len(ACTORS) + 1 + len(cases))
    consensus = load(root / "consensus.json")
    seats = load(root / "reconstruction.json")["relationships"]
    ok(consensus["conflicts"] == 0 and consensus["common"] > 0)
    ok(sorted(x["seat"] for x in seats) == list(range(7)))
    ok(all(x["users"] == len(users) and len(x["epochs"]) >= 3 for x in seats))
    files = sorted((root / "proofs").glob("*.bcs"))
    ok(
        len(files) == len(users)
        and all(re.fullmatch("[0-9a-f]{64}", f.stem) for f in files)
    )
    with ThreadPoolExecutor(3) as pool:
        receipts = sorted(
            pool.map(lambda f: readproof(root, c["pin"], c["waypoint"], f.stem), files),
            key=lambda r: r["version"],
        )
    cash = Counter({a["seed"]: SUPPLY})
    fees = Counter()
    seq = Counter()
    m = None
    checked = peak = aborted = 0
    gas_aborted = 0
    tests = []
    package = publication(root / "package.json", c["payload"])
    for idx, (v, db) in enumerate(zip(receipts, users)):
        sender = v["payer"]
        for k, value in dict(
            hash=v["tx_hash"],
            sender=sender,
            sequence=seq[sender],
            success=v["success"],
            version=v["version"],
            gas=v["gas"],
            module=v["module"],
            function=v["function"],
            args=v["args"],
        ).items():
            ok(db[k] == value, "database " + k)
        ok(v["sequence"] == seq[sender] and v["gas"] >= 0)
        seq[sender] += 1
        fees[sender] += v["gas"]
        cash[sender] -= v["gas"]
        if idx < len(ACTORS):
            receiver = a[ACTORS[idx]]
            ok(
                v["success"]
                and sender == a["seed"]
                and v["function"] == "transfer"
                and v["module"] == "1".zfill(64) + "::libra2_account"
            )
            ok(v["args"] == [receiver, encode(80000000)])
            cash[sender] -= 80000000
            cash[receiver] += 80000000
        elif idx == len(ACTORS):
            ok(
                v["success"]
                and sender == a["publisher"]
                and v["function"] == "publish_package_txn"
            )
            ok(
                v["module"] == "1".zfill(64) + "::code" and v["args"] == package,
                "published package",
            )
        else:
            step = order[idx - len(ACTORS) - 1]
            ok(
                step["hash"] == v["tx_hash"]
                and all(step[k] == v[k] for k in ("version", "execution", "success"))
            )
            call = cases[step["label"]]
            check_entry(call, v, a, c)
            if v["success"]:
                f = root / "proofs" / (v["tx_hash"][2:] + ".bcs")
                proof_args = independent(f, c, v, library)
                actual = decode(v["market"])
                predicted = apply(m, call, sender, cash, c, actual)
                ok(predicted == actual, "state divergence at " + step["label"])
                m = actual
                invariants(m)
                peak = max(peak, m["escrow"])
                checked += 1
                if step["label"] == "no-parties":
                    tests = controls(proof_args)
            else:
                aborted += 1
                gas_aborted += v["gas"]
        locked = m["vault"] + m["reserve"] + m["bonds"] + m["protected"] if m else 0
        ok(
            min(cash.values()) >= 0
            and sum(cash.values()) + sum(fees.values()) + locked == SUPPLY,
            "supply",
        )
    ok(dict(cash) == load(root / "balances.json"), "balances")
    ok(m["escrow"] == m["bonds"] == 0 and m["vault"] == 220000)
    ok(
        [m["people"][a[who]]["credit"] for who in ("buyer", "north", "south")]
        == [0, 160000, 60000]
    )
    ok(len(tests) == 5 and m["people"][a["buyer"]]["gross"] == 1000000)
    return dict(
        pin=c["pin"],
        users=len(users),
        seats=len(seats),
        common=consensus["common"],
        conflicts=consensus["conflicts"],
        minimumEpochs=min(len(x["epochs"]) for x in seats),
        successfulWorkshop=checked,
        rejected=aborted,
        failures={
            step["label"]: cases[step["label"]]["abort"]
            for step in steps
            if not step["success"]
        },
        negativeControls=tests,
        gas=sum(fees.values()),
        gasOnAbort=gas_aborted,
        gasByRole={name: fees[key] for name, key in a.items()},
        paid=sum(j["state"] == 4 for j in m["jobs"].values()),
        refunded=sum(j["state"] == 5 for j in m["jobs"].values()),
        peakEscrow=peak,
        cash=sum(cash.values()),
        vault=m["vault"],
        reserve=m["reserve"],
        protected=m["protected"],
        bonds=m["bonds"],
        escrow=m["escrow"],
        supply=SUPPLY,
        officeFees=m["fees"],
        principal={name: m["people"][a[name]] for name in ("buyer", "north", "south")},
    )


if __name__ == "__main__":
    run = Path(os.environ["R"])
    name = (run / "trial").read_text().strip()
    ok(re.fullmatch("z-x-e2p1c1-[0-9]+", name))
    print(
        json.dumps(replay(run / name, Path(os.environ["V"]) / "blst.dylib"), indent=2)
    )
