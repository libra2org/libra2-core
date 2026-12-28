"""External reconstruction from authenticated events and service receipts.
No imports from the scheduler, services, or native state transition.
"""

import copy, hashlib, json, sys

if not __debug__:
    raise RuntimeError("checks must be enabled")
from pathlib import Path
from nacl.signing import VerifyKey
from nacl.exceptions import BadSignatureError


def load(f):
    return json.loads(f.read_bytes())


def digest(tag, v):
    return hashlib.sha256(
        b"LIBRA2/070/"
        + tag.encode()
        + bytes(1)
        + json.dumps(v, separators=(",", ":")).encode()
    ).digest()


def verify(key, tag, v, sig):
    VerifyKey(bytes.fromhex(key)).verify(digest(tag, v), bytes.fromhex(sig))


def initial(config):
    c = config["charter"]
    roles = [a["roles"] for a in c["founders"]]
    keys = [bytes(r[i]).hex() for i in (0, 1) for r in roles] + [
        bytes(c[k]).hex() for k in ["gate", "issuer"]
    ]
    gas = [bytes(r[2]).hex() for r in roles]
    assert len(set(keys + gas)) == 11
    return dict(
        charter=bytes(config["anchor"]["charter"]).hex(),
        deployment="",
        gas=gas,
        keys=keys,
        admission=bytes(c["nonce"]).hex(),
        generation=[0] * 5,
        changed=[],
        committee=[bytes(k).hex() for k in c.get("seats", [[0] * 32] * 7)],
        revoked=[False] * 5,
        retired=[],
        rev=0,
        sequence=[0] * 3,
        cash=[300, 0, 0],
        retained=[0] * 3,
        escrow=0,
        tick=0,
        mode="",
        jobs=[],
        version=[0] * 32,
    )


def owner(n):
    return [0, 1, 2, 10, 12][n]


def replay(b, pkt, now, net, *, preview=False):
    cmd, sigs, who = pkt
    domain, expires, epoch, tick, op, rows, extra, base = cmd
    assert base == b["rev"]
    assert domain == net and tick == b["tick"] and epoch == b["generation"]
    assert now < expires <= now + 120000000 and 0 <= who < 3 and not b["revoked"][who]
    assert len(rows) <= 16 and [x[0] for x in rows] == sorted(set(x[0] for x in rows))
    v = copy.deepcopy(b)
    v["rev"] += 1
    v["sequence"][who] += 1
    roles = set()
    new = []

    def debit(i, x):
        assert v["cash"][i] >= x >= 0
        y = min(v["retained"][i], x)
        v["cash"][i] -= x
        v["retained"][i] -= y
        return y

    def pay(i, x, y):
        assert 0 <= y <= x
        v["cash"][i] += x
        v["retained"][i] += y

    if not b["rev"]:
        mode, packed = extra.split("/", 1)
        add = json.loads(packed)
        assert len(add) == 6 and digest("admission", add).hex() == b["admission"]
        assert op == "open" and not rows and mode in ("live", "fixture")
        v["keys"] += add
        assert not set(add) & set(v["committee"])
        assert len(set(v["keys"] + v["gas"])) == 17 and all(
            len(bytes.fromhex(k)) == 32 and int(k, 16) for k in add
        )
        roles.update([0, 1, 2])
        if mode == "live":
            roles.add(10)
            v["retained"].append(0)
        v.update(
            mode=mode,
            deployment=net,
            cash=[100] * 3 if mode == "fixture" else [240, 30, 15, 15],
        )
    elif op == "admit":
        assert not rows and not extra and b["mode"] == "live" and base == 1
        roles.update([7, 10, 12])
        v["cash"][-1:] = [10, 5]
        v["retained"].append(0)
    elif op == "swap":
        updates = json.loads(extra)
        assert (
            rows
            and len(updates) == len(rows)
            and json.dumps(updates, separators=(",", ":")) == extra
        )
        for t, change in zip(rows, updates):
            rev, src, dst, fee = change
            assert all(type(i) == int for i in change)
            j = next(x for x in v["jobs"] if x["terms"] == t)
            assert not j["incident"] and j["phase"] in (
                "reserved",
                "primary",
                "unknown_B",
            )
            assert tick - t[5] < (2 if j["phase"] == "reserved" else 5)
            assert rev == j["right"] and src == j["supplier"] >= 2 and src != dst
            assert 2 <= dst < len(v["cash"]) and 1 <= fee <= min(t[6], 9)
            roles.update(map(owner, (t[1], src, dst)))
            j.update(supplier=dst, price=fee, right=v["rev"], transferred=True)
    elif op == "tick":
        assert not rows and 1 <= int(extra) <= 3 and tick + int(extra) <= 512
        roles.add(8)
        v["tick"] += int(extra)
    elif op in ("rotate", "revoke"):
        x, k = extra.split("/")
        a = int(x)
        assert (
            not rows
            and 0 <= a < len(b["cash"])
            and not b["revoked"][a]
            and len(b["retired"]) < 16
        )
        roles.add(7)
        i = owner(a)
        v["changed"].append([a, b["generation"][a], tick])
        v["retired"].append(b["keys"][i])
        v["generation"][a] += 1
        if op == "rotate":
            assert (
                k not in b["committee"] + b["keys"] + b["gas"] + b["retired"]
                and len(bytes.fromhex(k)) == 32
                and int(k, 16)
            )
            roles.add(i)
            new.append(k)
            v["keys"][i] = k
        else:
            assert not k and (a >= 3 or sum(b["revoked"][:3]) < 2)
            v["revoked"][a] = True
    elif op == "vote":
        assert not rows and extra == str(b["rev"])
        roles.update((0, 1, 2))
    else:
        assert rows
        if op not in FACTS:
            assert not extra
        for t in rows:
            idx, a, s, version, lane, start, f, d, p, z = t
            assert (
                0 <= idx < 32
                and a in [0, 2]
                and 0 <= s < 32
                and (0 <= lane < 48 or (64 <= lane < 80 and z >= 2))
                and ((a == 0 and s < 31) or (a == 2 and s == 31 and not z))
            )
            alt = 2 + (lane % 64) // 16
            assert alt < len(v["cash"])
            ak = owner(alt)
            assert lane < 16 or (z and b["mode"] == "live")
            if op in ("reserve", "commission"):
                assert tick == start <= 507 and v["version"][s] == version
                assert (
                    1 <= f <= 12
                    and 1 <= d <= 6
                    and ((p == z == 0) or (1 <= p <= 3 and 1 <= z <= f))
                )
                if v["mode"] == "fixture":
                    assert [f, d, p, z] == ([12, 6, 1, 9] if not a else [12, 6, 0, 0])
                for item in v["jobs"]:
                    q = item["terms"]
                    assert idx != q[0] and (s != q[2] or item["phase"] == "uncut")
                    if q[4] % 16 == lane % 16:
                        assert not item["incident"]
                        assert start - q[5] >= (5 if q[9] and z else 3)
                roles.update([a, 1])
                if z:
                    roles.add(ak)
                debit(a, p)
                pay(alt, p, p)
                income = [debit(a, f), debit(1, d)]
                v["version"][s] += 1
                v["jobs"].append(
                    dict(
                        terms=t,
                        phase="reserved",
                        paid=0,
                        applied=False,
                        incident=False,
                        permits=[[0] * 4, [0] * 4],
                        supplier=alt if z else 0,
                        price=z,
                        right=v["rev"],
                        specialist=False,
                        transferred=False,
                        earned=income,
                    )
                )
                if op == "reserve":
                    continue
            matches = [j for j in v["jobs"] if j["terms"] == t]
            assert len(matches) == 1
            j = matches[0]
            alt, z = j["supplier"], j["price"]
            phase = j["phase"]
            u, w = j["earned"]
            dt = tick - start
            assert not j["incident"]
            if op == "cancel":
                roles.update((a, 1))
                if z:
                    roles.add(owner(alt))
            elif op == "apply":
                roles.add(6)
            elif op.startswith("unknown_"):
                roles.add(8)
            elif not op.startswith("incident_"):
                roles.update((3, 9))
            if op in ("cut", "commission"):
                assert phase == "reserved" and 0 <= dt < 2
                j["permits"][0] = [v["rev"], epoch[1], tick, 1]
                roles.add(4)
                j["phase"] = "primary"
            elif op in ("expire_uncut", "cancel"):
                assert phase == "reserved" and (op == "cancel" or dt >= 2)
                pay(a, f, u)
                pay(1, d, w)
                j["phase"] = "uncut"
            elif op in ("handoff", "rescue"):
                if op == "rescue":
                    assert (
                        len(b["cash"]) == 5
                        and lane & 64
                        and alt == 2
                        and z == t[9] >= 2
                    )
                    assert not b["revoked"][2] and not j["transferred"] and dt < 5
                    j.update(right=v["rev"], supplier=3, specialist=True)
                    roles.update((a, 10, 12))
                    alt = 3
                assert phase in ("primary", "unknown_B") and dt >= 3
                pay(1, d, w)
                if z and dt < 5:
                    roles.add([0, 4, 5, 11, 13][alt])
                    j["permits"][1] = [v["rev"], epoch[alt], tick, alt]
                    j["phase"] = "backup"
                else:
                    pay(a, f, u)
                    j["phase"] = "unfinished"
            elif op in ("unknown_B", "unknown_C"):
                assert phase == ("primary" if op == "unknown_B" else "backup")
                j["phase"] = op
            elif op == "finish_B":
                assert phase in ("primary", "unknown_B")
                pay(1, f + d, f + w)
                j.update(phase="accepted", paid=1)
            elif op == "finish_C":
                assert phase in ("backup", "unknown_C")
                share = int(j["specialist"])
                if share:
                    pay(4, 1, 1)
                pay(alt, z - share, z - share)
                pay(a, f - z, max(0, u - z))
                j.update(phase="accepted", paid=alt)
            elif op == "expire_cut":
                assert phase in ("backup", "unknown_C") and dt >= 5
                pay(a, f, u)
                j["phase"] = "unfinished"
            elif op in (
                "incident_B",
                "incident_reverse_B",
                "incident_C",
                "incident_reverse_C",
            ):
                j["incident"] = True
            else:
                assert op == "apply" and phase == "accepted" and not j["applied"]
                j["applied"] = True
    for i in roles - {3, 6, 7, 8, 9}:
        assert not b["revoked"][(i - 4) // 2 if i >= 10 else i % 3]
    for supplier in range(2, 5):
        assert (
            sum(
                (j["supplier"] == supplier or (j["specialist"] and supplier == 4))
                and j["phase"] not in ("accepted", "unfinished", "uncut")
                and tick < j["terms"][5] + 5
                for j in v["jobs"]
            )
            <= 2
        ), "capacity"
    if preview:
        assert (
            sum(v["cash"])
            + sum(
                j["terms"][6]
                * (
                    j["phase"]
                    in ("reserved", "primary", "unknown_B", "backup", "unknown_C")
                )
                + j["terms"][7] * (j["phase"] in ("reserved", "primary", "unknown_B"))
                for j in v["jobs"]
            )
            == 300
        )
        return sorted(roles)
    keys = [(b if b["rev"] else v)["keys"][i] for i in sorted(roles)] + new
    assert len(sigs) == len(keys) + 2 * (op in FACTS)
    for k, sig in zip(keys, sigs):
        verify(k, "intent", cmd, sig)
    if op in FACTS:
        for i, sig in zip((3, 9), sigs[-2:]):
            verify(
                b["keys"][i],
                "journal",
                certificate(b, op, rows, json.loads(extra), i),
                sig,
            )
    v["escrow"] = sum(
        (
            j["terms"][6]
            if j["phase"] in ["reserved", "primary", "backup", "unknown_B", "unknown_C"]
            else 0
        )
        + (j["terms"][7] if j["phase"] in ["reserved", "primary", "unknown_B"] else 0)
        for j in v["jobs"]
    )
    assert sum(v["cash"]) + v["escrow"] == 300 and all(
        0 <= y <= x for x, y in zip(v["cash"], v["retained"])
    )
    stock = [j["terms"][2] for j in v["jobs"] if j["phase"] != "uncut"]
    assert len(stock) == len(set(stock)) <= 32
    need = sum(
        dict(
            reserved=6,
            primary=5,
            unknown_B=4,
            backup=3,
            unknown_C=2,
            accepted=int(not j["applied"]),
        ).get(j["phase"], 0)
        for j in v["jobs"]
    )
    assert v["rev"] + 512 - v["tick"] + need <= 1024
    return v


def audit(folder, data=None):
    cfg = load(folder / "deployment.json")
    net = digest("deployment", cfg["anchor"]).hex()
    assert net == load(folder / "pin.json")
    b = initial(cfg)
    p = data if data is not None else load(folder / "proof.json")
    assert p[0]["anchor"] == cfg["anchor"]
    native = cfg["anchor"]["chain"] == 4
    if not native:
        assert bytes(cfg["anchor"]["charter"]) == digest("charter", cfg["charter"])
        assert cfg["anchor"]["mechanism"] in ("direct", "replicated")
    if native:
        assert len(p) == 8 and [r["replica"] for r in p[1:]] == list(range(7))
        for r in p[1:]:
            assert (
                r["status"] == "PASS"
                and r["power"] == 70
                and r["threshold"] == 47
                and r["verified"] == len(p[0]["events"])
            )
    last = 0
    seen = set()
    for e in p[0]["events"]:
        assert e["version"] > last and e["hash"] not in seen
        seen.add(e["hash"])
        last = e["version"]
        b = replay(b, e["packet"], e["time_us"], net)
        if not native:
            assert e["hash"] == digest("packet", e["packet"]).hex()
            if cfg["anchor"]["mechanism"] == "replicated":
                witnesses = e["replicas"]
                assert len(witnesses) >= 2 and set(witnesses) <= set(
                    ["replica0", "replica1", "replica2"]
                )
                keys = cfg["charter"]["replicas"]
                assert len(set(map(bytes, keys))) == 3
                for r, sig in witnesses.items():
                    verify(
                        bytes(keys[int(r[-1])]).hex(),
                        "replica",
                        [net, b["rev"], e["packet"]],
                        sig,
                    )
        assert (
            e["book"] == b
            and e["revision"] == b["rev"]
            and e["cash"] == b["cash"]
            and e["escrow"] == b["escrow"]
        )
    assert p[0]["terminal"] == b
    if native:
        assert all(r["cash"] == b["cash"] and r["escrow"] == b["escrow"] for r in p[1:])
    for who, index in (("plant", 3), ("consumer", 6), ("custody", 9)):
        receipts = load(folder / (who + ".json"))
        actual = {}
        for info, sig in receipts:
            verify(b["keys"][index], "effect", info, sig)
            domain, action, term, at = info
            key = (term[0], action)
            assert domain == net and key not in actual
            actual[key] = [term, at]
        expected = {}
        for e in p[0]["events"]:
            _, _, _, at, op, terms, _, _ = e["packet"][0]
            if op in (["apply"] if index == 6 else ["commission", "cut"]):
                for t in terms:
                    expected[t[0], "use" if index == 6 else "cut"] = [t, at]
        if index == 6:
            assert set(actual) == set(expected)
            for key, (t, at) in actual.items():
                earliest = next(
                    e["book"]["tick"]
                    for e in p[0]["events"]
                    if any(
                        j["terms"] == t and j["phase"] == "accepted"
                        for j in e["book"]["jobs"]
                    )
                )
                assert t == expected[key][0] and earliest <= at <= expected[key][1]
        else:
            assert actual == expected
        if index != 6:
            verify(
                b["keys"][index],
                "history",
                [net, who, load(folder / (who + "-queue.json"))],
                load(folder / (who + "-queue.sig.json")),
            )
        if index == 6:
            continue
        from plant_test import audit_queue

        audit_queue(
            b,
            who,
            load(folder / (who + "-queue.json")),
            load(folder / (who + "-journal.json")),
        )
        durable = {}
        for fact, sig in load(folder / (who + "-journal.json")):
            verify(b["keys"][index], "journal", fact, sig)
            assert fact[0:2] == [net, b["charter"]]
            for t in fact[3]:
                key = (t[0], fact[-1][3])
                assert key not in durable
                durable[key] = sig
        for e in p[0]["events"]:
            cmd, signatures, _ = e["packet"]
            if cmd[4] in FACTS:
                for t in cmd[5]:
                    assert (
                        durable[t[0], json.loads(cmd[6])[3]]
                        == signatures[-2 if index == 3 else -1]
                    )
    return b


FACTS = {
    "finish_B",
    "finish_C",
    "expire_cut",
    "handoff",
    "rescue",
    "incident_B",
    "incident_reverse_B",
    "incident_C",
    "incident_reverse_C",
}


def certificate(b, op, terms, span, source):
    secondary = op in ("finish_C", "expire_cut", "incident_C", "incident_reverse_C")
    seq = 1 + secondary
    lo, at, queued, n = span
    assert n == seq and queued == 0 and all(type(i) == int for i in span)
    negative = op in ("handoff", "rescue", "expire_cut") or (
        source == (3 if "reverse" in op else 9) and op.startswith("incident")
    )
    if source == (3 if "reverse" in op else 9) and op.startswith("incident"):
        at = terms[0][5] + (5 if secondary else 3)
    assert 0 <= lo <= at <= b["tick"]
    chain = []
    for t in terms:
        j = next(x for x in b["jobs"] if x["terms"] == t)
        history = j["permits"][:seq]
        issued, generation, start, issuer = history[-1]
        assert issued and lo == start
        limit = t[5] + (5 if secondary else 3)
        i = j["supplier"] if secondary else 1
        assert i == issuer
        if negative:
            assert at == limit
        else:
            assert at < limit and (
                generation == b["generation"][i]
                or any(
                    n == i and g == generation and at < end
                    for n, g, end in b["changed"]
                )
            )
        chain.append(history)
    return [
        b["deployment"],
        b["charter"],
        "drained-fence" if negative else "finished-part",
        terms,
        chain,
        [lo, at, 0, seq],
    ]
