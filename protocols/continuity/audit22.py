"""Fail-closed replay of every economic effect supported by the XXII campaign."""

import copy
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from roles import (
    KEEPERS,
    check,
    ACTORS,
    CLIENTS,
    FIRMS,
    LIMIT,
    ZERO,
    ROLES,
    normalize,
    serial,
    use_product,
    demand,
)
from roles import (
    ACTORS as ACCOUNTS,
    BACKUPS,
    NOMINEES,
    SCENARIOS,
    interruption,
    opportunity,
)
from ledger22 import decode, SUPPLY
from portable import ok


def material(expected):
    data = (HERE / "workshop/sources/industry.move").read_bytes()
    ok(hashlib.sha256(data).hexdigest() == expected)
    return data


from native19 import readproof
from channel import load

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "constitution"))
from audit20 import controls, encode, independent, publication


def by(rows, key, ident):
    found = [row for row in rows if row[key] == ident]
    ok(len(found) == 1, "missing or ambiguous " + key)
    return found[0]


def transform(previous, current, tx, cash, anchor):
    sender = tx["payer"]
    task = tx["function"]

    def unpack(x):
        if len(x) == 16:
            return int.from_bytes(bytes.fromhex(x), "little")
        ok(len(x) == 66 and x[:2] == "20")
        return x[2:]

    pin, *args = map(unpack, tx["args"])
    ok(pin == anchor["pin"])
    addr = anchor["addresses"]
    if task == "form":
        ok(
            previous is None
            and sender == addr["publisher"]
            and args == [addr["registry"], addr["steward"]]
        )
        cash[sender] -= 4240000
        return dict(
            pin=pin,
            registrar=args[0],
            steward=args[1],
            people=[],
            grants=[],
            jobs=[],
            vault=0,
            reserve=4000000,
            protected=240000,
            bonds=0,
            fees=0,
            escrow=0,
            bids=[],
            covers=[],
            contingent=0,
        )
    m = copy.deepcopy(previous)

    def person(key):
        return by(m["people"], "id", key)

    def job(key):
        return by(m["jobs"], "id", key)

    def after(key):
        return by(current["jobs"], "id", key)

    if task in ("bid", "collect"):
        ok(sender in [addr[n] for n in KEEPERS])
        if task == "bid":
            price, until = args
            ok(0 < price <= 200000 and until == anchor["until"] and len(m["bids"]) < 8)
            ok(all(b["keeper"] != sender for b in m["bids"]))
            m["bids"].append(
                dict(keeper=sender, price=price, until=until, earned=0, drawn=0)
            )
        else:
            b = by(m["bids"], "keeper", sender)
            amount = b["earned"] - b["drawn"]
            ok(not args and amount > 0)
            b["drawn"] += amount
            m["vault"] -= amount
            cash[sender] += amount
        return m
    key = args[0]
    if task == "permit":
        ok(key in [addr[n] for n in FIRMS])
        if sender == m["registrar"]:
            ok(key not in [p["id"] for p in m["people"]])
            m["people"].append(
                dict(
                    id=key,
                    controller=key,
                    successor=ZERO,
                    approved=False,
                    joined=False,
                    recovering=False,
                    retired=False,
                    generation=1,
                    credit=0,
                    gross=0,
                    open=0,
                    role=0,
                    ask=0,
                    assembly=0,
                    expiry=0,
                    confirmed=False,
                )
            )
        else:
            ok(sender == m["steward"] and not person(key)["approved"])
            person(key)["approved"] = True
    elif task == "join":
        nominee, amount, role, ask, assembly = args
        p = person(sender)
        ok(p["approved"] and not p["joined"])
        ok(
            amount == (LIMIT if role == 1 else 0)
            and any(sender == addr[n] and role == r for n, r in ROLES.items())
        )
        ok(ask == 0 if role == 1 else 120000 <= ask <= 450000)
        ok(assembly == 0 if role != 2 else 120000 <= assembly <= 450000)
        p.update(
            successor=nominee,
            credit=amount,
            role=role,
            ask=ask,
            assembly=assembly,
            joined=True,
            expiry=by(current["people"], "id", sender)["expiry"],
        )
        m["vault"] += amount
        cash[sender] -= amount
    elif task == "rotate":
        p = person(key)
        if anchor.get("kind") in SCENARIOS:
            prime = next(n for n in NOMINEES if addr[n] == key)
            nominee = addr[NOMINEES[prime]]
            ok(
                len(args) == 1
                and p["joined"]
                and p["generation"] == 1
                and p["successor"] == nominee
                and p["controller"] == key
            )
            if not p["confirmed"]:
                ok(sender == nominee and not p["recovering"])
                p["confirmed"] = True
            else:
                ok(interruption(m, key) is not None, "unproven turnover")
                if not p["recovering"]:
                    ok(sender == nominee)
                    p["recovering"] = True
                else:
                    ok(sender == m["steward"])
                    p.update(generation=2, controller=nominee, recovering=False)
            return m
        ok(
            sender == addr["heir"] == p["successor"]
            and not p["confirmed"]
            and key == addr["east"]
        )
        p["confirmed"] = True
    elif task == "grant":
        root, w, vendor, limit, expiry = args
        p = person(root)
        ok(
            root != vendor
            and p["joined"]
            and not p["recovering"]
            and not p["retired"]
            and person(vendor)["joined"]
            and expiry == anchor["until"]
            and limit == LIMIT
        )
        row = dict(
            agent=w,
            root=root,
            supplier=vendor,
            generation=p["generation"],
            limit=limit,
            used=0,
            until=expiry,
            revoked=False,
            accepted=False,
        )
        if sender == p["controller"]:
            ok(
                sum(g["root"] == root for g in m["grants"]) < 6
                and all(g["agent"] != w for g in m["grants"])
            )
            m["grants"].append(row)
        else:
            ok(sender == w and by(m["grants"], "agent", w) == row)
            by(m["grants"], "agent", w)["accepted"] = True
    elif task in ("order", "backed"):
        ident, supplier, n, a, b, parent, lot = args
        fee, who = 0, ZERO
        if task == "backed":
            who, parent = parent, ZERO
            fee, lot = divmod(lot, 6)
            ok(0 < fee <= 200000)
            if who != ZERO:
                bid = by(m["bids"], "keeper", who)
                ok(bid["price"] == fee and bid["until"] > after(key)["expires"] - 40)
        m["covers"].append(dict(preferred=who, ceiling=fee, winner=ZERO, closed=0))
        m["contingent"] += fee
        charge = n + fee
        grant = by(m["grants"], "agent", sender)
        p = person(grant["root"])
        vendor = person(supplier)
        ok(
            not p["recovering"]
            and not p["retired"]
            and not vendor["retired"]
            and grant["accepted"]
            and not grant["revoked"]
            and grant["generation"] == p["generation"]
        )
        ok(grant["supplier"] == supplier and p["open"] < 2 and charge <= p["credit"])
        ok(p["gross"] + charge <= LIMIT and grant["used"] + charge <= grant["limit"])
        ok(sum(q["gross"] for q in m["people"]) + charge <= 3000000, "sponsor limit")
        ok(
            lot < 6
            and a >= 10
            and b >= 10
            and a + b <= 92
            and ident == serial(pin, sender, lot, parent, supplier)
        )
        ok(all(j["id"] != ident for j in m["jobs"]))
        owner = p["id"]
        stage = 1
        if parent != ZERO:
            source = job(parent)
            owner = source["owner"]
            stage = source["stage"] + 1
            ok(
                source["state"] == 4
                and (source["lot"], source["a"], source["b"]) == (lot, a, b)
            )
            if stage == 2:
                ok(source["supplier"] == p["id"] and vendor["role"] == 3)
            else:
                ok(stage == 3 and p["id"] == owner and supplier == source["root"])
        else:
            ok(p["role"] == 1 and vendor["role"] == 2)
        ok(n == (vendor["assembly"] if stage == 3 else vendor["ask"]))
        for other in m["jobs"]:
            if other["state"] == 5 and not other["review"]:
                continue
            if stage == 1:
                ok((other["stage"], other["owner"], other["lot"]) != (1, owner, lot))
            else:
                ok(other["parent"] != parent)
        due = after(key)["expires"]
        ok(0 < due - 40 < min(grant["until"], vendor["expiry"]))
        p["credit"] -= charge
        p["gross"] += charge
        p["open"] += 1
        grant["used"] += charge
        m["bonds"] += n // 8
        m["reserve"] -= n // 8
        m["escrow"] += n
        m["jobs"].append(
            dict(
                id=key,
                root=p["id"],
                owner=owner,
                generation=p["generation"],
                worker=sender,
                supplier=supplier,
                stage=stage,
                parent=parent,
                price=n,
                a=a,
                b=b,
                lot=lot,
                review=0,
                state=1,
                expires=due,
                result=0,
                right=0,
            )
        )
    else:
        j = job(key)
        p, s = person(j["root"]), person(j["supplier"])
        n = j["price"]
        if task == "deliver":
            _, x, y = args
            review = after(key)["review"]
            ok(
                not s["recovering"]
                and sender == s["controller"]
                and j["state"] == 1
                and j["expires"] - 40 <= review - 18 <= j["expires"]
            )
            j.update(result=x, right=y, review=review, state=2)
        elif task == "hold":
            ok(not p["recovering"] and p["controller"] == sender and j["state"] == 2)
            j["state"] = 3
        else:
            ok(j["state"] in {"refund": [1], "consume": [2], "resolve": [2, 3]}[task])
            a, b = j["a"], j["b"]
            paid = (
                task != "refund"
                and (j["result"], j["right"])
                == [(a + 2, b + 4), (a, b), (a, a + b)][j["stage"] - 1]
            )
            if task == "consume":
                ok(not p["recovering"] and sender == p["controller"] and paid)
            index = m["jobs"].index(j)
            cover = m["covers"][index]
            now = current["covers"][index]["closed"]
            cover["closed"] = now
            due = j["expires"] + 1 if task == "refund" else j["review"]
            ok(now >= j["expires"] - 40)
            if task == "refund" or (task == "resolve" and j["state"] == 2):
                ok(now >= due, "too early")
            amount = cover["ceiling"]
            m["contingent"] -= amount
            if (
                amount
                and sender in {b["keeper"] for b in m["bids"]}
                and (cover["preferred"] in (sender, ZERO) or now >= due + 12)
            ):
                cover["winner"] = sender
                by(m["bids"], "keeper", sender)["earned"] += amount
            else:
                p["credit"] += amount
            p["open"] -= 1
            m["bonds"] -= n // 8
            m["reserve"] += n // 8
            m["escrow"] -= n
            j["state"] = 4 if paid else 5
            if paid:
                s["credit"] += n - 40000
                cash[m["registrar"]] += 30000
                cash[m["steward"]] += 10000
                m["fees"] += 40000
                m["vault"] -= 40000
            else:
                p["credit"] += n
    return m


def replay(root, library, *, observe=None):
    c = load(root / "anchor.json")
    a = c["addresses"]
    extended = c["kind"] in SCENARIOS
    ok(extended)
    accounts = ACCOUNTS if extended else ACTORS
    ok(set(a) == {"seed", *accounts})
    ok(
        c["pin"] == load(root / "pin.json")
        and len(set(a.values())) == len(accounts) + 1
    )
    ok(c["source"] == hashlib.sha256(material(c["source"])).hexdigest())
    users = load(root / "verified-users.json")
    seats = load(root / "reconstruction.json")["relationships"]
    consensus = load(root / "consensus.json")
    ok(
        len(seats) == 7
        and all(row["users"] == len(users) and len(row["epochs"]) >= 3 for row in seats)
    )
    ok(consensus["conflicts"] == 0 and consensus["common"] > 0)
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
        if idx < len(accounts):
            receiver = a[accounts[idx]]
            ok(
                v["success"]
                and sender == a["seed"]
                and v["function"] == "transfer"
                and v["module"] == "1".zfill(64) + "::libra2_account"
            )
            ok(v["args"] == [receiver, encode(80000000)])
            cash[sender] -= 80000000
            cash[receiver] += 80000000
        elif idx == len(accounts):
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
            ok(
                v["module"] == a["publisher"] + "::lot" and v["success"],
                "unexpected abort or method",
            )
            proof_args = independent(
                root / "proofs" / (v["tx_hash"][2:] + ".bcs"), c, v, library
            )
            actual = decode(v["market"])
            expected = transform(m, actual, v, cash, c)
            ok(expected == actual, "state divergence at " + str(v["version"]))
            if observe is not None:
                observe(v, m, actual)
            m = actual
            checked += 1
            if (
                v["function"] in ("consume", "resolve", "refund", "deliver")
                and not tests
            ):
                tests = controls(proof_args)
            held = [j for j in m["jobs"] if j["state"] < 4]
            ok(m["escrow"] == sum(j["price"] for j in held))
            ok(
                m["bonds"]
                == sum(j["price"] // 8 for j in held)
                == 4000000 - m["reserve"]
                <= 800000
            )
            ok(m["protected"] == 240000)
            ok(
                m["contingent"]
                == sum(t["ceiling"] for t in m["covers"] if not t["closed"])
            )
            ok(
                m["vault"]
                == m["escrow"]
                + sum(p["credit"] for p in m["people"])
                + m["contingent"]
                + sum(b["earned"] - b["drawn"] for b in m["bids"])
            )
            ok(max(Counter(j["supplier"] for j in held).values(), default=0) <= 3)
            peak = max(peak, m["escrow"])
        locked = 0 if not m else m["vault"] + m["reserve"] + m["bonds"] + m["protected"]
        ok(
            min(cash.values()) >= 0
            and sum(cash.values()) + sum(fees.values()) + locked == SUPPLY,
            "supply",
        )
    ok(
        dict(cash) == load(root / "balances.json")
        and m == normalize(load(root / "final.json")),
        "snapshot",
    )
    byid = {j["id"]: j for j in m["jobs"]}
    products = []
    paid = [j for j in byid.values() if j["state"] == 4]
    for j in paid:
        if j["stage"] == 3:
            finish = byid[j["parent"]]
            products.append(use_product(byid[finish["parent"]], finish, j))
    observed = []
    choices = []
    verified = {}
    payments = {v["args"][1][2:]: v for v in receipts if v["function"] == "consume"}
    orders = {v["args"][1][2:]: v for v in receipts if v["function"] == "order"}
    seed = load(root / "reveal.json")["seed"]
    ok(
        hashlib.sha256(seed.encode()).hexdigest()
        == (root.parent / "started").read_text().strip()
    )
    for n in FIRMS + (BACKUPS if extended else ()):
        principal = next((k for k, v in NOMINEES.items() if v == n), n)
        # Recovery ends before shift one. The scheduled entrant never joins.
        if principal == "entrant" and not any(p["id"] == a[principal] for p in m["people"]):
            ok(all(p["id"] != a[n] for p in m["people"]))
            ok(not any(v["payer"] == a[n] for v in receipts))
            ok(not (root / (n + "-business.ndjson")).exists())
            continue
        for line in (root / (n + "-business.ndjson")).read_text().splitlines():
            r = json.loads(line)
            if r["event"] == "used":
                ok(r["owner"] == a[n])
                observed.append(
                    {k: v for k, v in r.items() if k not in ("event", "ms")}
                )
            if r["event"] == "choice":
                if extended:
                    ok(
                        n in CLIENTS
                        and r["need"]
                        == opportunity(seed, r["need"]["lot"], n, c["kind"])
                    )
                if c["kind"] in ("industry", "soak"):
                    ok(r["need"] == demand(seed, r["need"]["lot"], n))
                choices.append(dict(customer=n, **r))
            if r["event"] == "verified-sale":
                tx = payments[r["job"]]
                j = byid[r["job"]]
                ok(
                    j["supplier"] == a[principal]
                    and r["net"] == j["price"] - 40000
                    and tx["version"] == r["version"]
                    and tx["tx_hash"] == "0x" + r["hash"]
                )
                verified[r["job"]] = tx["version"]
    for j in byid.values():
        if j["stage"] == 2:
            ok(
                verified[j["parent"]] < orders[j["id"]]["version"],
                "earned-only procurement",
            )
    sort = lambda rows: sorted(rows, key=lambda r: r["product"])
    ok(sort(products) == sort(observed), "consumer record")
    ok(
        len(choices)
        == len(CLIENTS)
        * (
            6
            if c["kind"] in ("market", "stranger")
            else 2 if c["kind"] in ("failed", "nosteward", "noheir") else 1
        )
    )
    roles = {n: dict(gas=fees[addr], cash=cash[addr]) for n, addr in a.items()}
    for n, portion in (("registry", 30000), ("steward", 10000), ("keeper", 0)):
        roles[n]["gasMargin"] = portion * len(paid) - roles[n]["gas"]
    for name in KEEPERS:
        bid = by(m["bids"], "keeper", a[name])
        roles[name].update(
            earned=bid["earned"],
            drawn=bid["drawn"],
            gasMargin=bid["earned"] - roles[name]["gas"],
        )
    if c["kind"] != "unpaid":
        ok(m["escrow"] == m["bonds"] == m["contingent"] == 0)
    for name, addr in a.items():
        roles[name]["address"] = addr
    versions = [
        dict(
            version=v["version"],
            tx=v["tx_hash"],
            op=v["function"],
            payer=v["payer"],
            gas=v["gas"],
            job=(
                v["args"][1][2:]
                if v["function"]
                in ("backed", "order", "deliver", "consume", "resolve", "refund")
                else None
            ),
        )
        for v in receipts
    ]
    return dict(
        pin=c["pin"],
        versions=versions,
        covers=m["covers"],
        bids=m["bids"],
        contingent=m["contingent"],
        bonds=m["bonds"],
        kind=c["kind"],
        users=len(users),
        native=checked,
        seats=len(seats),
        common=consensus["common"],
        epochs=min(len(q["epochs"]) for q in seats),
        conflicts=consensus["conflicts"],
        controls=tests,
        gas=sum(fees.values()),
        supply=SUPPLY,
        cash=sum(cash.values()),
        vault=m["vault"],
        reserve=m["reserve"],
        protected=m["protected"],
        escrow=m["escrow"],
        peak=peak,
        paid=len(paid),
        refunds=sum(j["state"] == 5 for j in byid.values()),
        operatorFees=m["fees"],
        offers={p["id"]: [p["ask"], p["assembly"]] for p in m["people"]},
        roles=roles,
        proceeds=verified,
        products=products,
        choices=choices,
        jobs=list(byid.values()),
        people=m["people"],
    )


def runpath(folder):
    name = (folder / "trial").read_text().strip()
    ok(re.fullmatch("z-x-e2p1c1-[0-9]+", name))
    return folder / name


import subprocess as sp, tempfile

get = load


def rebuild(folder):
    root = runpath(folder)
    c = get(root / "anchor.json")
    pub = c["addresses"]["publisher"]
    check(len(bytes.fromhex(pub)) == 32 and len(pub) == 64)
    with tempfile.TemporaryDirectory() as tmp:
        package = Path(tmp) / "package"
        dest = Path(tmp) / "payload.json"
        (package / "sources").mkdir(parents=True)
        (package / "sources/industry.move").write_bytes(material(c["source"]))
        (package.parent / "libra2-move").symlink_to(
            HERE.parents[1] / "libra2-move", target_is_directory=True
        )
        (package / "Move.toml").write_text(
            (HERE / "workshop/Move.toml")
            .read_text()
            .replace("../../../libra2-move", "../libra2-move")
        )
        sp.run(
            [
                Path(os.environ["BIN"]) / "libra2",
                "move",
                "build-publish-payload",
                "--package-dir",
                package,
                "--named-addresses",
                "institution=0x" + pub,
                "--included-artifacts",
                "none",
                "--json-output-file",
                dest,
                "--skip-fetch-latest-git-deps",
                "--assume-yes",
            ],
            check=True,
            timeout=900,
            stdout=sp.DEVNULL,
        )
        args = publication(dest, c["payload"])
    (tx,) = [
        r
        for r in get(root / "verified-users.json")
        if r["function"] == "publish_package_txn"
    ]
    check(tx["success"] and tx["sender"] == pub and tx["args"] == args)
    return dict(name=folder.name, transaction=tx["hash"], payload=c["payload"])


if __name__ == "__main__":
    print(
        json.dumps(
            replay(
                runpath(Path(os.environ["R"])), Path(os.environ["V"]) / "blst.dylib"
            ),
            indent=2,
        )
    )
