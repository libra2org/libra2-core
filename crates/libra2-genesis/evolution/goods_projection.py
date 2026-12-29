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
from goods import digest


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
        b"LIBRA2/090/" + label.encode() + b"\0" + compact(value)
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

    body = b"L2-EVOLUTION-090" + compact(book)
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


BOARD = {2, 7, 8}
INITIAL = [110, 110, 30, 20, 10, 10, 10, 0]
DONE = {"paid", "cancelled"}


def authority(op, rows):
    if not rows:
        if op == "enroll":
            return {0, 1, 2, 7, 8, 10, 12}
        if op == "fund":
            return {0, 1, 2}
        if op == "pause":
            return {7}
        require(op in ("resume", "wind", "close", "form"), "unknown mandate")
        return BOARD
    require(
        len(rows) <= 2
        and all(
            type(t) is list
            and len(t) == 10
            and all(type(v) is int and 0 <= v <= 65535 for v in t)
            for t in rows
        ),
        "terms",
    )
    buyers = {t[1] for t in rows}
    require(
        buyers <= {0, 1}
        and [t[1] for t in rows] == sorted(buyers)
        and len({t[8] for t in rows}) == 1,
        "joint scope",
    )
    if op == "dispute":
        return buyers
    witnesses = {2, 3, 9}
    if op == "deliver":
        return witnesses
    require(op in ("bind", "reserve", "cancel", "start", "pay"), "service")
    if op in ("reserve", "bind") and rows[0][9]:
        witnesses.update(BOARD)
    if op in ("reserve", "bind", "pay") and rows[0][7] == 10:
        witnesses.add(10)
    return buyers | witnesses


def projection(jobs, rev, org, closed):
    if rev < 5:
        n = rev + 2
        return INITIAL[:n] + [sum(INITIAL[n:])], 0, [], 0
    paid = [j["terms"] for j in jobs.values() if j["phase"] == "paid"]
    held = [j["terms"] for j in jobs.values() if j["phase"] not in DONE]
    cash = list(INITIAL)
    for i in (0, 1):
        cash[i] -= sum(t[7] for t in paid + held if t[1] == i)
        require(cash[i] >= 4, "customer reserve")
    cash[3] += sum(t[7] == 10 for t in paid)
    cash[2] += sum(t[7] - (t[7] == 10) - bool(t[9]) for t in paid)
    distributions = []
    earnings = 0
    for generation in range(1, (org or closed) + 1):
        earnings = sum(t[9] == generation for t in paid)
        capital = 6 + earnings
        q = capital // 3
        if generation == org:
            cash[7] = capital
            for i in (2, 5, 6):
                cash[i] -= 2
        else:
            require(not any(t[9] == generation for t in held), "unresolved closure")
            distribution = [capital - 2 * q, q, q]
            distributions.append(distribution)
            for i, value in zip((2, 5, 6), distribution):
                cash[i] += value - 2
    escrow = sum(t[7] for t in held)
    require(
        min(cash) >= 0 and escrow <= 40 and sum(cash) + escrow == 300, "conservation"
    )
    return cash, escrow, distributions, earnings


def transition(jobs, op, rows, rev, data, org, phase, paused):
    opening = op in ("bind", "reserve")
    sheet = rows[0][8]
    group = [j["terms"] for j in jobs.values() if j["terms"][8] == sheet]
    if opening:
        require(
            not paused
            and len(jobs) + len(rows) <= 32
            and not group
            and sheet
            and len(data) == 64
            and bytes.fromhex(data).hex() == data
            and int(data, 16),
            "resource reuse",
        )
        require(len({(t[4], t[9]) for t in rows}) == 1, "incompatible grouping")
        for t in rows:
            i, c, w, h, m, d, r, p, s, g = t
            require(
                i not in jobs
                and p in ((5,) if len(rows) == 2 else (9, 10))
                and (not g or g == org and phase == "ACTIVE"),
                "tariff or generation",
            )
            require(
                0 < w <= 12
                and 0 < h <= 12
                and m < 16
                and 2 <= d <= 100
                and r in (0, 1)
                and (h <= 10 or (r and w <= 10)),
                "requirements",
            )
            jobs[i] = dict(
                terms=t,
                phase="started" if op == "bind" else "reserved",
                permit=rev if op == "bind" else 0,
                artifact=data,
            )
        if len(rows) == 2:

            def dims(t):
                return [
                    (a, b) for a, b in (t[2:4], t[2:4][::-1])[: 1 + t[6]] if b <= 10
                ]

            require(
                any(
                    w + u <= 12 or h + v <= 10
                    for w, h in dims(rows[0])
                    for u, v in dims(rows[1])
                )
                and max(t[5] for t in rows) >= 3,
                "no joint solution",
            )
        return
    if op in ("start", "cancel"):
        require(rows == group, "incomplete joint authorization")
    for t in rows:
        j = jobs[t[0]]
        require(j["terms"] == t, "changed beneficiary")
        prior = j["phase"]
        if op in ("start", "cancel"):
            require(prior == "reserved", "already permitted")
            if op == "start":
                require(not paused and (not t[9] or phase == "ACTIVE"), "paused")
                j.update(permit=rev, phase="started")
            else:
                j["phase"] = "cancelled"
        elif op == "deliver":
            require(prior == "started", "delivery")
            j["phase"] = "delivered"
        elif op == "dispute":
            require(prior in ("started", "delivered"), "dispute")
            j["phase"] = "disputed"
        else:
            require(
                op == "pay"
                and prior in ("started", "delivered", "disputed")
                and j["permit"]
                and t[9] in (0, org),
                "duplicate or unearned payment",
            )
            j["phase"] = "paid"


def ledger(cfg, proof, pin):
    anchor = cfg["anchor"]
    events = proof[0]["events"]
    require(events and tagged("deployment", anchor).hex() == pin, "deployment")
    eq(proof[0]["anchor"], anchor, "proof anchor")
    keys, gas, members, kind = identities(cfg, events[0]["packet"][0][6])
    charter = key(anchor["charter"]).hex()
    jobs = {}
    signatures = 0
    phase = "NEW"
    paused = False
    org = closed = last = 0
    generation = [0] * 7
    seen = set()
    for rev, event in enumerate(events, 1):
        cmd, sigs, payer = event["packet"]
        net, end, gens, previous, op, rows, data, domain = cmd
        require(
            all(
                type(x) is int
                for x in (
                    event["version"],
                    event["revision"],
                    event["time_us"],
                    previous,
                    payer,
                    end,
                    *gens,
                )
            )
            and event["version"] > last
            and event["revision"] == rev
            and event["hash"] not in seen
            and payer == 0
            and previous == rev - 1
            and rev <= 256,
            "sequence",
        )
        last = event["version"]
        seen.add(event["hash"])
        require(
            0 < end - event["time_us"] <= 120000000
            and net == pin
            and gens == generation
            and domain == charter
            and type(data) is str
            and bool(data) == (op in ("bind", "reserve", "enroll")),
            "binding",
        )
        require(
            rev <= 120
            or op
            in (
                "start",
                "cancel",
                "deliver",
                "pay",
                "dispute",
                "resume",
                "wind",
                "close",
            ),
            "drain",
        )
        signers = authority(op, rows)
        require(len(sigs) == len(signers), "approvals")
        for k, sig in zip(sorted(signers), sigs):
            verify(keys[k], "intent", cmd, sig)
        signatures += len(sigs)
        if rev <= 5:
            require(not rows and op == ("enroll" if rev == 1 else "fund"), "endowment")
            phase = "OPEN" if rev == 5 else "ENROLLING"
        elif rows:
            transition(jobs, op, rows, rev, data, org, phase, paused)
        elif op == "form":
            require(
                not paused and phase == "OPEN" and closed < 8 and not org, "enterprise"
            )
            phase = "ACTIVE"
            org = closed + 1
            generation[5] = generation[6] = org
        elif op == "wind":
            require(phase == "ACTIVE", "wind-down")
            phase = "WINDING"
        elif op == "close":
            require(phase == "WINDING", "closure")
            closed, org, phase = org, 0, "OPEN"
        else:
            require(op == ("resume" if paused else "pause"), "control")
            paused = not paused
        cash, escrow, distributions, earnings = projection(jobs, rev, org, closed)
        book = event["book"]
        expected = dict(
            charter=charter,
            deployment=pin,
            gas=gas,
            keys=keys,
            admission=key(cfg["charter"]["nonce"]).hex(),
            generation=generation,
            committee=members if kind == "native" else ["00" * 32] * 7,
            rev=rev,
            sequence=[rev, 0, 0],
            cash=cash,
            retained=[0] * len(cash),
            escrow=escrow,
            phase=phase,
            jobs=list(jobs.values()),
            org=org,
            closed=closed,
            earnings=earnings,
            distributions=distributions,
            paused=paused,
        )
        eq(book, expected, "full projected book")
        eq([event["cash"], event["escrow"]], [cash, escrow], "ledger balances")
        if kind == "native":
            require(
                event["actor"] == 0 and raw_profile(book) == event["raw"], "profile BCS"
            )
        else:
            require(
                event["hash"] == tagged("packet", event["packet"]).hex(), "control hash"
            )
            if kind == "replicated":
                votes = event["replicas"]
                require(
                    len(votes) >= 2
                    and set(votes) <= {"replica0", "replica1", "replica2"},
                    "replica quorum",
                )
                for who, sig in votes.items():
                    verify(
                        members[int(who[-1])],
                        "replica",
                        [pin, rev, event["packet"]],
                        sig,
                    )
    eq(proof[0]["terminal"], book, "terminal")
    if kind == "native":
        require(len(proof) == 8, "database count")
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
    return kind, book, jobs, signatures


def geometry(rows, artifact):
    # Interval comparisons over both products and free patches. No layout search,
    # stock journal, cutter simulator or consumer implementation is invoked.
    require(
        artifact["profile"] == "libra2/090/pool"
        and artifact["requirements"] == digest(rows)
        and artifact["sheets"] == 1
        and artifact["materials"] == [rows[0][4]],
        "stock binding",
    )
    parts = artifact["placements"]
    patches = artifact["remnants"]
    operations = artifact["operations"]
    require(
        len(parts) == len(operations) == len(rows) and len(patches) <= 120, "part count"
    )
    req = {r[0]: r for r in rows}
    rects = []
    used = 0
    for i, c, s, x, y, w, h in parts:
        _, buyer, a, b, m, deadline, rotate = req.pop(i)
        require(
            c == buyer
            and m == rows[0][4]
            and ((w, h) == (a, b) or rotate and (w, h) == (b, a)),
            "geometry",
        )
        rects.append([s, x, y, w, h])
        used += w * h
    rects.extend(patches)
    for index, (s, x, y, w, h) in enumerate(rects):
        require(
            all(type(v) is int for v in rects[index])
            and s == 0
            and 0 <= x <= 12 - w < 12
            and 0 <= y <= 10 - h < 10,
            "rectangle",
        )
        for _, a, b, u, v in rects[:index]:
            require(a + u <= x or x + w <= a or b + v <= y or y + h <= b, "overlap")
    require(sum(w * h for _, _, _, w, h in rects) == 120, "material loss")
    deadlines = {r[0]: r[5] for r in rows}
    finishes = {}
    clock = 1
    for i, start, end in operations:
        require(
            all(type(v) is int for v in (i, start, end))
            and clock <= start < end <= deadlines.pop(i)
            and end == start + 1,
            "machine",
        )
        clock = finishes[i] = end
    require(not deadlines and not req, "missing outputs")
    return used, finishes


def consumption(rows, artifact, row):
    _, finishes = geometry(rows, artifact)
    i, c, w, h, m, _, _ = row
    origin = next(t[2:5] for t in artifact["placements"] if t[0] == i)
    image = digest(artifact)
    component = digest(
        ["libra2/090/pool", image, i, c, *origin, w, h, bytes([m + 1]).hex() * (w * h)]
    )
    return dict(
        demand=i,
        customer=c,
        material=m,
        area=w * h,
        finish=finishes[i],
        component=component,
        artifact=image,
    )


def audit(cfg, proof, pin, receipts, local, events):
    kind, book, jobs, n = ledger(cfg, proof, pin)
    keys = book["keys"]
    paid = {str(i): j for i, j in jobs.items() if j["phase"] == "paid"}
    require(set(paid) == set(receipts), "missing or excess paid receipt")
    permissions = set()
    effects = {}
    for e in events:
        if e["event"] == "requirement":
            net, rows, limit, shared = e["spec"]
            owner = e["signer"]
            require(
                net == pin and owner in (0, 1) and (len(rows) == 1 or shared is True),
                "sharing",
            )
            t = next(t for t in rows if t[1] == owner)
            require(t[7] <= limit <= 18, "cap")
            verify(keys[owner], "request", e["spec"], e["signature"])
            permissions.add((digest(rows), owner))
        if e["event"] == "effect":
            sheet = e["sheet"]
            require(sheet not in effects, "duplicate stock effect")
            rows = e["rows"]
            group = [j for j in jobs.values() if j["terms"][8] == sheet]
            eq(rows, [j["terms"] for j in group], "stock allocation")
            art = e["artifact"]
            require(
                group
                and all(
                    j["permit"] and tagged("artifact", art).hex() == j["artifact"]
                    for j in group
                ),
                "permit",
            )
            used, ends = geometry([t[:7] for t in rows], art)
            eq(
                e["quality"],
                dict(
                    valid=True,
                    sheets=1,
                    used=used,
                    free=120 - used,
                    finish=max(ends.values()),
                ),
                "effect quality",
            )
            effects[sheet] = used
    for j in jobs.values():
        t = j["terms"]
        group = [q["terms"] for q in jobs.values() if q["terms"][8] == t[8]]
        require((digest(group), t[1]) in permissions, "missing customer consent")
    for k, bundle in receipts.items():
        j = paid[k]
        t = j["terms"]
        rows = [q["terms"][:7] for q in jobs.values() if q["terms"][8] == t[8]]
        eq(bundle["rows"], rows, "withdrawn order")
        art = bundle["artifact"]
        require(
            t[8] in effects and tagged("artifact", art).hex() == j["artifact"],
            "unverified payment",
        )
        use = consumption(rows, art, t[:7])
        eq(bundle["use"], use, "component delivery")
        verify(
            keys[t[1]],
            "used",
            [pin, t, j["permit"], j["artifact"], bundle["use"]],
            bundle["signature"],
        )
    for k, bundle in local.items():
        row = bundle["row"]
        require(k == str(row[0]) and row[0] not in jobs, "duplicate route")
        use = consumption([row], bundle["artifact"], row)
        eq(bundle["use"], use, "local use")
        verify(keys[row[1]], "local", [pin, row, bundle["use"]], bundle["signature"])
    return dict(
        mechanism=kind,
        revisions=book["rev"],
        signatures=n,
        verified_local=len(local),
        external_paid=len(receipts),
        sheets_cut=len(effects),
        used_cells=sum(effects.values()),
        free_cells=120 * len(effects) - sum(effects.values()),
        cash=book["cash"],
        escrow=book["escrow"],
        paid_by_customer=[
            sum(j["terms"][7] for j in paid.values() if j["terms"][1] == owner)
            for owner in range(2)
        ],
        closed=book["closed"],
        open_org=book["org"],
        deployment=pin,
        history=digest(proof),
        receipts=digest(receipts),
        local=digest(local),
    )


def negatives(args):
    failures = []
    for label in (
        "signature",
        "committee",
        "funding",
        "state",
        "stock",
        "application",
        "receipt",
        "consent",
        "customer",
        "reuse",
    ):
        cfg, proof, pin, receipts, local, events = copy.deepcopy(args)
        e = proof[0]["events"]
        first = next(iter(receipts))
        bundle = receipts[first]
        if label == "signature":
            e[0]["packet"][1].pop()
        if label == "committee":
            e[-1]["book"]["committee"][0] = "ff" * 32
        if label == "funding":
            e[1]["cash"][0] += 1
        if label == "state":
            e[-1]["book"]["phase"] = "OTHER"
        if label == "stock":
            events.append(next(e for e in events if e["event"] == "effect"))
        if label == "application":
            bundle["use"]["area"] += 1
        if label == "receipt":
            receipts.clear()
        if label == "consent":
            events[:] = [x for x in events if x["event"] != "requirement"]
        if label == "customer":
            bundle["signature"] = "00" * 64
        if label == "reuse":
            local[first] = dict(row=bundle["rows"][0])
        try:
            audit(cfg, proof, pin, receipts, local, events)
        except (BadSignatureError, ValueError):
            failures.append(label)
        else:
            raise ValueError("accepted mutation " + label)
    return failures


def load_args(d):
    return tuple(
        load(d / (f + ".json"))
        for f in ("deployment", "proof", "pin", "receipts", "local", "events")
    )


def run(root, verify_only):
    records = {}
    mutations = {}
    output = root / "goods-projection.json"
    for p in sorted(root.glob("z-*/proof.json")):
        args = load_args(p.parent)
        try:
            result = audit(*args)
            records[p.parent.name] = result
            if result["mechanism"] not in mutations and result["external_paid"]:
                mutations[result["mechanism"]] = negatives(args)
        except Exception as exc:
            raise RuntimeError("invalid history " + p.parent.name) from exc
    require(
        records
        and len({row["deployment"] for row in records.values()}) == len(records),
        "deployment reuse",
    )
    totals = {
        k: sum(r[k] for r in records.values())
        for k in (
            "revisions",
            "signatures",
            "verified_local",
            "external_paid",
            "sheets_cut",
            "used_cells",
            "free_cells",
        )
    }
    report = dict(
        status="PASS",
        totals=totals,
        deployments=records,
        rejected=mutations,
        scope="All complete z-*/proof.json histories. Native inclusion requires the separate validator DB replay. External material totals count logged effects only.",
    )
    if verify_only or (root / "checksums.sha256").exists():
        eq(load(output), report, "projection drift")
    else:
        temp = output.with_suffix(".partial")
        temp.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
        temp.replace(output)
    print(
        "PASS",
        len(records),
        "histories",
        totals,
        sum(map(len, mutations.values())),
        "negative cases",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    run(Path(os.environ["R"]), parser.parse_args().verify)
