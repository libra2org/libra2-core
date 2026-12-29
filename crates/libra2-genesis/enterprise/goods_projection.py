"""Replay signed obligations with a balance projection independent of the transition code.

The native DB audit remains the source of authenticated transaction inclusion.
Here every liquid account and every locked leg is recomputed from the complete
order set at each revision. The posted balances are comparison targets only.
"""

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path

from nacl.signing import VerifyKey
from nacl.exceptions import BadSignatureError
from goods import request, digest

BOARD = {1, 7, 8}
OWNER = {2: 2, 3: 10}
EFFECT = {3, 6, 7, 8, 9}
ROSTER = {
    "propose": {0, 1, 2, 10},
    "negotiate": {10, 12},
    "ratify": BOARD | {0, 2, 12},
    "admit": BOARD,
    "activate": BOARD,
    "advance": BOARD,
    "wind": BOARD,
    "close": BOARD,
    "renew": BOARD,
    "resume": BOARD,
    "pause_b": {1},
    "pause_f": {7},
    "pause_g": {8},
}
ORIGIN = ["propose", "negotiate", "ratify", "admit", "activate"]
INITIAL = [
    [180, 40, 15, 65],
    [180, 40, 15, 15, 50],
    [180, 40, 15, 15, 10, 40],
    [180, 40, 15, 15, 10, 20, 20],
]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs), "duplicate field")
    return data


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def eq(actual, expected, field):
    require(digest(actual) == digest(expected), field)


def compact(x):
    return json.dumps(x, separators=(",", ":"), allow_nan=False).encode()


def tagged(label, value):
    return hashlib.sha256(
        b"LIBRA2/080/" + label.encode() + b"\0" + compact(value)
    ).digest()


def u64(n):
    require(type(n) is int and 0 <= n < 1 << 64, "uint64")
    return n.to_bytes(8, "little")


def key(k):
    require(
        type(k) is list and len(k) == 32 and all(type(v) is int for v in k) and any(k),
        "key",
    )
    return bytes(k)


def sequence(raw):
    size = len(raw)
    prefix = bytearray()
    while size >= 128:
        prefix.append((size & 127) | 128)
        size >>= 7
    return bytes(prefix) + bytes([size]) + raw


def charter_bcs(c):
    head = b"".join(key(c[k]) for k in ("policy", "nonce", "issuer", "gate"))
    identities = b""
    for identity in c["founders"]:
        require(
            identity["status"] == "Active"
            and identity["generation"] == 0
            and identity["measurement"] == c["policy"]
            and identity["until"] == 1024,
            "identity",
        )
        identities += (
            b"".join(map(key, identity["roles"]))
            + u64(0)
            + u64(1024)
            + key(c["policy"])
            + b"\0"
        )
    require(c["lab"] is True and c["max_orders"] == 32, "unsupported charter")
    return head + identities + b"".join(map(key, c["seats"])) + b"\x01" + u64(32)


def raw_profile(book):
    def amounts(items):
        return bytes([len(items)]) + b"".join(map(u64, items))

    body = b"L2-ENTERPRISE-080" + compact(book)
    return (
        bytes.fromhex(book["gas"][0])
        + u64(book["rev"])
        + sequence(body)
        + amounts(book["cash"])
        + amounts(book["retained"])
        + u64(book["escrow"])
    ).hex()


def identities(config, extra):
    c = config["charter"]
    a = config["anchor"]
    require(
        len(c["founders"]) == 3 and all(len(m["roles"]) == 3 for m in c["founders"]),
        "founders",
    )
    keys = [key(m["roles"][i]).hex() for i in (0, 1) for m in c["founders"]]
    keys.extend([key(c["gate"]).hex(), key(c["issuer"]).hex()])
    gas = [key(m["roles"][2]).hex() for m in c["founders"]]
    new = json.loads(extra)
    require(
        type(new) is list
        and len(new) == 6
        and compact(new).decode() == extra
        and tagged("admission", new) == key(c["nonce"]),
        "admission",
    )
    keys += new
    if a["chain"] == 4:
        require(
            a["policy"] == c["policy"]
            and a["unique"] == c["nonce"]
            and hashlib.sha256(charter_bcs(c)).digest() == key(a["charter"]),
            "native BCS charter",
        )
        require(len(c["seats"]) == 7, "committee")
        members = [key(v).hex() for v in c["seats"]]
        kind = "native"
    else:
        kind = a["mechanism"]
        require(
            a["chain"] == 0
            and kind in ("replicated", "direct")
            and tagged("charter", c) == key(a["charter"]),
            "control charter",
        )
        members = [key(v).hex() for v in c["replicas"]]
        require(len(members) == (3 if kind == "replicated" else 0), "replicas")
    roster = keys + gas + members
    require(
        len(set(roster)) == len(roster)
        and all(
            len(v) == 64 and int(v, 16) and bytes.fromhex(v).hex() == v for v in roster
        ),
        "duplicate key",
    )
    return keys, gas, members, kind


def verify(pub, label, obj, sig):
    require(type(sig) is str and len(sig) == 128, "signature")
    VerifyKey(bytes.fromhex(pub)).verify(tagged(label, obj), bytes.fromhex(sig))


def approvals(op, rows):
    if op in ROSTER:
        require(not rows, "spurious orders")
        return ROSTER[op]
    require(
        1 <= len(rows) <= 2 and [t[0] for t in rows] == sorted(set(t[0] for t in rows)),
        "basket",
    )
    providers = {OWNER[t[3]] for t in rows}
    by_op = {
        "reserve": BOARD | {0, 12} | providers,
        "authorize": BOARD | {0, 12} | providers,
        "transfer": {0, 1, 3, 9, 10},
        "start": {1} | providers,
        "uncertain": {3, 9},
        "deliver": EFFECT | providers,
        "complete": EFFECT | providers | {0, 1},
        "settle": {0, 1},
        "cancel": {0, 1, 3, 9} | providers,
        "expire": {0, 1, 3, 9},
    }
    return by_op[op]


def obligations(claims, op, rows, rev, data):
    require(bool(data) == (op in ("propose", "deliver", "complete")), "artifact scope")
    if op in ("deliver", "complete", "transfer"):
        require(len(rows) == 1, "scope")
    for t in rows:
        i, p, f, k = t
        require(
            all(type(x) is int for x in t)
            and 0 <= i < 64
            and 10 <= p <= 18
            and 6 <= f <= 10
            and k in OWNER,
            "order bounds",
        )
        if op in ("reserve", "authorize"):
            require(i not in claims and len(claims) < 16, "duplicate order")
            fast = op == "authorize"
            claims[i] = dict(
                terms=list(t),
                phase="started" if fast else "reserved",
                receipt="",
                opened=rev,
                permit=rev if fast else 0,
                transferred=False,
            )
            continue
        j = claims[i]
        require(t == j["terms"], "changed terms")
        age = rev - 1 - j["opened"]
        phase = j["phase"]
        if op in ("expire", "cancel", "transfer", "start"):
            require(phase == "reserved", "already permitted")
            if op == "expire":
                require(age >= 4, "premature release")
            if op in ("expire", "cancel"):
                j["phase"] = "cancelled"
            else:
                require(age < 4, "expired permit")
                if op == "start":
                    j.update(phase="started", permit=rev)
                else:
                    require(k == 2 and not j["transferred"], "duplicate substitution")
                    j["terms"][3] = 3
                    j["transferred"] = True
        elif op == "uncertain":
            require(phase == "started", "missing permit")
            j["phase"] = "unknown"
        elif op == "settle":
            require(phase == "delivered", "pending or duplicate settlement")
            j["phase"] = "paid"
        else:
            require(
                phase in ("unknown", "started") and op in ("deliver", "complete"),
                "unearned",
            )
            j.update(phase="paid" if op == "complete" else "delivered", receipt=data)


def projection(claims, rev, closed):
    if rev <= 4:
        require(not claims and not closed, "formation")
        return INITIAL[rev - 1], 0, 0, 0, [], []
    orders = list(claims.values())
    accepted = [j["terms"] for j in orders if j["phase"] == "paid"]
    held = [j["terms"] for j in orders if j["phase"] not in ("cancelled", "paid")]
    revenue = sum(t[1] for t in accepted)
    paid = len(orders) + sum(t[2] + 2 for t in accepted)
    fees = sum(t[2] + 2 for t in held)
    advances = sum(t[1] for t in held)
    bonds = 2 * len(held)
    outstanding = fees + advances + bonds
    cash = [
        180 - revenue - advances,
        32,
        0,
        0,
        10 + len(orders),
        16 + len(accepted),
        16 + len(accepted),
        16 + revenue - paid - fees,
    ]
    for k in (2, 3):
        lanes = sum(t[3] == k for t in held)
        require(lanes <= 1, "overlapping service")
        cash[k] = 15 + sum(t[2] for t in accepted if t[3] == k) - 2 * lanes
    spend = [[j["opened"], j["terms"][2] + 3] for j in orders]
    require(
        sum(v for r, v in spend if rev - r < 8) <= 39
        and cash[7] >= 4
        and fees <= 26
        and paid - revenue + sum(max(0, t[2] + 2 - t[1]) for t in held) <= 6,
        "limits",
    )
    distribution = []
    if closed:
        require(not held, "dissolved liability")
        q = cash[7] // 4
        distribution = [cash[7] - 2 * q, q, q]
        for index, amount in zip((1, 5, 6), distribution):
            cash[index] += amount
        cash[7] = 0
    require(sum(cash) + outstanding == 300 and min(cash) >= 0, "conservation")
    return cash, outstanding, revenue, paid, spend, distribution


def receipt(bundle, j, net, consumer):
    # Independently inspect coordinate intervals and lane order. The runtime
    # checker uses rasterized cells. This projection never runs the organizer.
    order = j["terms"][0]
    req = request(order)
    eq(bundle["request"], req, "specification")
    artifact = bundle["artifact"]
    h = digest(artifact)
    require(h == j["receipt"], "missing committed artifact")
    for item in [bundle["candidate"], artifact["plan"], artifact]:
        require(
            item["order"] == order
            and item["request_hash"] == digest(req)
            and item["version"] == req["version"],
            "wrong job",
        )
    count = len(req["parts"])
    w0, h0 = req["stock"]
    for plan in (bundle["candidate"], artifact["plan"]):
        require(
            1 <= plan["sheets"] <= count and len(plan["placements"]) == count, "bill"
        )
        used = [0] * plan["sheets"]
        for idx, row in enumerate(plan["placements"]):
            part, s, x, y, w, hgt = row
            require(
                all(type(z) is int for z in row)
                and idx == part
                and 0 <= s < len(used)
                and 0 <= x <= w0 - w
                and 0 <= y <= h0 - hgt
                and sorted([w, hgt]) == sorted(req["parts"][idx]),
                "limits",
            )
            for _, other, a, b, u, v in plan["placements"][:idx]:
                require(
                    s != other
                    or x + w <= a
                    or a + u <= x
                    or y + hgt <= b
                    or b + v <= y,
                    "overlap",
                )
            used[s] += w * hgt
        require(all(used), "empty sheet")
    eq(
        artifact["manifest"],
        [[s, n, w0 * h0 - n] for s, n in enumerate(used)],
        "material",
    )
    ops = artifact["operations"]
    require(sorted(row[0] for row in ops) == list(range(count)), "omitted part")
    kit = []
    for idx, (i, s, start, cut, lane, test, end) in enumerate(ops):
        dims = req["parts"][i]
        require(
            all(type(z) is int for z in ops[idx])
            and plan["placements"][i][1] == s
            and 0 <= start < cut <= test < end <= req["deadline"]
            and lane in (0, 1)
            and cut - start == (sum(dims) + 3) // 4
            and end - test == 5,
            "operation",
        )
        for _, _, x, y, z, t, u in ops[:idx]:
            require(
                (start >= y or x >= cut) and (lane != z or test >= u or t >= end),
                "resource conflict",
            )
        kit.append([i, *dims, end])
    finish = max(op[-1] for op in ops)
    require(artifact["makespan"] == finish, "finish")
    waste = w0 * h0 * len(used) - sum(used)
    quality = dict(
        valid=True,
        order=order,
        artifact_hash=h,
        sheets=len(used),
        waste=waste,
        makespan=finish,
        on_time=True,
    )
    use = dict(
        order=order,
        accepted=True,
        artifact_hash=h,
        stock_used=len(used),
        assembled=count,
        waste=waste,
        kit_hash=digest([h, sorted(kit)]),
    )
    eq(bundle["quality"], quality, "quality")
    eq(bundle["consumption"], use, "application")
    verify(consumer, "consumed", [net, order, j["permit"], h, use], bundle["signature"])
    return len(used)


def lifecycle(op, rev, phase, until, claims):
    """Advance the state of the mandate separately from individual liabilities."""
    if rev <= 5:
        require(ORIGIN[rev - 1] == op, "formation")
        return ["PROPOSED", "NEGOTIATING", "CAPITALIZING", "CAPITALIZING", "ACTIVE"][
            rev - 1
        ], until
    require(
        op not in ORIGIN and phase != "DISSOLVED" and (rev < 128 or op == "close"),
        "retirement",
    )
    active = phase == "ACTIVE" and rev <= until
    if op in ("authorize", "reserve", "renew"):
        require(active, "no authority for new business")
    if op == "renew":
        paid = [j["terms"] for j in claims.values() if j["phase"] == "paid"]
        require(
            until == 32
            and all(j["phase"] in ("paid", "cancelled") for j in claims.values())
            and sum(p - f - 2 for _, p, f, _ in paid) > len(claims),
            "renewal criteria",
        )
        until = 64
    elif op == "wind":
        require(phase != "WINDING_DOWN", "duplicate wind-down")
        phase = "WINDING_DOWN"
    elif op == "close":
        require(phase == "WINDING_DOWN", "settlement priority")
        phase = "DISSOLVED"
    elif op == "transfer":
        require(phase == "ACTIVE", "inactive reassignment")
        phase = "RESTRUCTURING"
    elif op.startswith("pause_"):
        require(phase in ("ACTIVE", "RESTRUCTURING"), "invalid pause")
        phase = "SUSPENDED"
    elif op == "uncertain" and phase != "WINDING_DOWN":
        phase = "SUSPENDED"
    elif op == "resume":
        require(
            phase in ("RESTRUCTURING", "SUSPENDED")
            and rev <= until
            and not any(j["phase"] == "unknown" for j in claims.values()),
            "premature resumption",
        )
        phase = "ACTIVE"
    elif op == "advance":
        require(
            active
            or any(
                j["phase"] == "reserved" and rev - j["opened"] <= 4
                for j in claims.values()
            ),
            "no active clock",
        )
    return phase, until


def audit(config, proof, receipts, pin):
    primary = proof[0]
    events = primary["events"]
    require(
        events and tagged("deployment", config["anchor"]).hex() == pin, "deployment"
    )
    eq(config["anchor"], primary["anchor"], "anchor")
    keys, gas, members, kind = identities(config, events[0]["packet"][0][6])
    charter = key(config["anchor"]["charter"]).hex()
    approvals_count = 0
    generation = [0] * 7
    claims = {}
    phase, until = "NEW", 32
    hashes = set()
    last = 0
    for rev, event in enumerate(events, 1):
        cmd, sigs, payer = event["packet"]
        net, expiry, gens, previous, op, rows, data, domain = cmd
        require(
            all(
                type(x) is int
                for x in (previous, payer, expiry, event["time_us"], *gens)
            ),
            "integer coordinates",
        )
        require(
            phase != "DISSOLVED"
            and net == pin
            and domain == charter
            and payer == 0
            and previous == rev - 1
            and gens == generation
            and 0 < expiry - event["time_us"] <= 120000000,
            "intent",
        )
        require(
            type(event["revision"]) is int
            and type(event["version"]) is int
            and event["hash"] not in hashes
            and event["version"] > last
            and event["revision"] == rev,
            "order",
        )
        hashes.add(event["hash"])
        last = event["version"]
        phase, until = lifecycle(op, rev, phase, until, claims)
        signers = approvals(op, rows)
        require(len(sigs) == len(signers), "authority")
        for idx, sig in zip(sorted(signers), sigs):
            verify(keys[idx], "intent", cmd, sig)
        approvals_count += len(sigs)
        obligations(claims, op, rows, rev, data)
        if op == "transfer":
            generation[2] += 1
            generation[4] += 1
        if op == "close":
            generation = [v + 1 for v in generation]

        cash, escrow, revenue, paid, spend, distribution = projection(
            claims, rev, phase == "DISSOLVED"
        )
        book = event["book"]
        expected = dict(
            rev=rev,
            phase=phase,
            expiry=until,
            admission=key(config["charter"]["nonce"]).hex(),
            committee=members if kind == "native" else ["00" * 32] * 7,
            cash=cash,
            escrow=escrow,
            revenue=revenue,
            paid=paid,
            spend=spend,
            distribution=distribution,
            generation=generation,
            sequence=[rev, 0, 0],
            retained=[0] * len(cash),
            keys=keys,
            gas=gas,
            jobs=list(claims.values()),
            charter=charter,
            deployment=pin,
        )
        eq(book, expected, "book")
        eq([event["cash"], event["escrow"]], [cash, escrow], "ledger")
        if kind == "native":
            require(
                event["actor"] == 0 and raw_profile(book) == event["raw"],
                "profile bytes",
            )

        else:
            require(
                event["hash"] == tagged("packet", event["packet"]).hex(),
                "packet digest",
            )
            if kind == "replicated":
                proofs = event["replicas"]
                require(
                    len(proofs) >= 2
                    and set(proofs) <= {"replica0", "replica1", "replica2"},
                    "quorum",
                )
                for role, sig in proofs.items():
                    verify(
                        members[int(role[-1])],
                        "replica",
                        [pin, rev, event["packet"]],
                        sig,
                    )
    eq(primary["terminal"], book, "terminal")
    if kind == "native":
        require(len(proof) == 8, "missing databases")
        for n, r in enumerate(proof[1:]):
            eq(
                [
                    r[k]
                    for k in (
                        "replica",
                        "power",
                        "threshold",
                        "verified",
                        "cash",
                        "escrow",
                        "status",
                    )
                ],
                [n, 70, 47, rev, cash, escrow, "PASS"],
                "database",
            )
    required = {str(i): j for i, j in claims.items() if j["receipt"]}
    require(required.keys() == receipts.keys(), "consumption set")
    sheets = sum(receipt(receipts[k], job, pin, keys[6]) for k, job in required.items())
    return dict(
        mechanism=kind,
        revisions=rev,
        intent_signatures=approvals_count,
        verified_receipts=len(required),
        paid_orders=sum(j["phase"] == "paid" for j in claims.values()),
        sheets=sheets,
        cash=cash,
        escrow=escrow,
        paid=paid,
        revenue=revenue,
        distribution=distribution,
        history_sha256=digest(proof),
        receipts_sha256=digest(receipts),
        deployment=pin,
    )


def negatives(cfg, p, receipts, pin):
    tests = []
    for label in (
        "cash",
        "board",
        "generation",
        "terms",
        "missing receipt",
        "quantity",
        "evidence",
        "identity",
    ):
        bad = copy.deepcopy(p)
        bundles = copy.deepcopy(receipts)
        events = bad[0]["events"]
        item = next(iter(bundles.values()))
        if label == "cash":
            events[-1]["book"]["cash"][0] += 1
        elif label == "board":
            events[4]["packet"][1].pop()
        elif label == "generation":
            events[5]["packet"][0][2][0] += 1
        elif label == "terms":
            events[5]["packet"][0][5][0][1] += 1
        elif label == "missing receipt":
            bundles.clear()
        elif label == "quantity":
            item["consumption"]["assembled"] += 1
        elif label == "evidence":
            item["signature"] = "00" * 64
        else:
            events[0]["book"]["keys"][1] = events[0]["book"]["keys"][0]
        try:
            audit(cfg, bad, bundles, pin)
        except (ValueError, BadSignatureError):
            tests.append(label)
        else:
            raise RuntimeError("Accepted mutation " + label)
    return tests


def run(root, verify_only):
    output = root / "goods-projection.json"
    records = {}
    altered = {}
    for path in sorted(root.glob("e-*/proof.json")):
        d = path.parent
        args = [
            load(d / name)
            for name in ("deployment.json", "proof.json", "receipts.json", "pin.json")
        ]
        try:
            record = audit(*args)
        except Exception as exc:
            raise RuntimeError(f"projection failure {d.name}") from exc
        records[d.name] = record
        kind = record["mechanism"]
        if kind not in altered and record["verified_receipts"] and "conform" in d.name:
            altered[kind] = negatives(*args)
    require(
        records and len({x["deployment"] for x in records.values()}) == len(records),
        "deployment reuse",
    )
    totals = {
        k: sum(row[k] for row in records.values())
        for k in (
            "revisions",
            "intent_signatures",
            "verified_receipts",
            "paid_orders",
            "sheets",
        )
    }
    result = dict(
        status="PASS",
        scope="Independent obligation, signer, material and receipt projection over all complete proof files. Native transaction inclusion is verified by the separate database auditor.",
        deployments=records,
        totals=totals,
        rejected=altered,
    )
    if verify_only or (root / "checksums.sha256").exists():
        eq(load(output), result, "stale projection")
    else:
        temp = output.with_suffix(".partial")
        temp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        temp.replace(output)
    print(
        "PASS",
        len(records),
        "histories",
        totals,
        len(altered) * 8,
        "negative projections",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    run(Path(os.environ["R"]), parser.parse_args().verify)
