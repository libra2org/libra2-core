"""External reconstruction from authenticated events and service receipts.
No imports from the scheduler, services, or native state transition.
"""

import copy, hashlib, json

if not __debug__:
    raise RuntimeError("checks must be enabled")
from nacl.signing import VerifyKey


def load(f):
    return json.loads(f.read_bytes())


def digest(tag, v):
    return hashlib.sha256(
        b"LIBRA2/080/"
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
    if config["anchor"]["chain"] == 4:
        committee = [bytes(a).hex() for a in c["seats"]]
        assert len(committee) == 7 and len(set(committee + keys + gas)) == 18
        for k in committee + keys + gas:
            validkey(k)
    return dict(
        charter=bytes(config["anchor"]["charter"]).hex(),
        deployment="",
        gas=gas,
        keys=keys,
        admission=bytes(c["nonce"]).hex(),
        generation=[0] * 7,
        committee=[bytes(k).hex() for k in c.get("seats", [[0] * 32] * 7)],
        rev=0,
        sequence=[0] * 3,
        cash=[300, 0, 0],
        retained=[0] * 3,
        escrow=0,
        paid=0,
        revenue=0,
        spend=[],
        distribution=[],
        expiry=32,
        phase="NEW",
        jobs=[],
    )


BOARD = {1, 7, 8}
OWNER = {2: 2, 3: 10}
ROLE = {
    0: "owner0",
    1: "owner1",
    2: "owner2",
    3: "plant",
    6: "consumer",
    7: "issuer",
    8: "clock",
    9: "custody",
    10: "owner3",
    12: "owner4",
}


def validkey(k):
    assert (
        type(k) == str and len(k) == 64 and k == bytes.fromhex(k).hex() and int(k, 16)
    )


def replay(b, pkt, now, net, preview=False):
    cmd, proof, payer = pkt
    dep, end, gens, rev, op, rows, data, charter = cmd
    assert all(type(x) == int for x in [payer, end, rev, now, *gens])
    assert payer == 0 and 0 <= rev == b["rev"] < 128 and now < end <= now + 120000000
    assert net == dep and gens == b["generation"] and charter == b["charter"]
    assert not rev or b["deployment"] == net
    validkey(net)
    assert (
        type(rows) == list
        and len(rows) <= 2
        and [t[0] for t in rows] == sorted(set(t[0] for t in rows))
    )
    assert all(
        len(t) == 4 and all(type(x) == int and 0 <= x <= 65535 for x in t) for t in rows
    )
    assert bool(data) == (op in ("propose", "deliver", "complete")) and isinstance(
        data, str
    )
    s = copy.deepcopy(b)
    s["rev"] += 1
    s["sequence"][0] += 1
    cash = s["cash"]
    jobs = s["jobs"]
    phase = b["phase"]

    def move(src, dst, amount):
        assert amount >= 0
        if src is None:
            s["escrow"] -= amount
        else:
            cash[src] -= amount
        if dst is None:
            s["escrow"] += amount
        else:
            cash[dst] += amount
        assert min(cash + [s["escrow"]]) >= 0

    need = set()
    if rev < 5:
        assert (
            not rows
            and op == ("propose", "negotiate", "ratify", "admit", "activate")[rev]
        )
        s["phase"] = (
            "PROPOSED",
            "NEGOTIATING",
            "CAPITALIZING",
            "CAPITALIZING",
            "ACTIVE",
        )[rev]
        need = [{0, 1, 2, 10}, {10, 12}, BOARD | {0, 2, 12}, BOARD, BOARD][rev]
        if not rev:
            add = json.loads(data)
            assert len(add) == 6 and json.dumps(add, separators=(",", ":")) == data
            assert digest("admission", add).hex() == b["admission"]
            for k in add:
                validkey(k)
            s["keys"] += add
            assert (
                not set(add) & set(s["committee"])
                and len(set(s["keys"] + s["gas"])) == 17
            )
            s["deployment"] = net
        allocation = [180, 40, 15, 15, 10, 20, 20, 0]
        cash[:] = allocation[: rev + 3] + [sum(allocation[rev + 3 :])]
        if rev == 4:
            for member, v in ((1, 8), (5, 4), (6, 4)):
                move(member, 7, v)
        s["retained"] = [0] * len(cash)
    else:
        assert phase in ("ACTIVE", "SUSPENDED", "WINDING_DOWN", "RESTRUCTURING")
        active = phase == "ACTIVE" and rev < b["expiry"]
        if not rows:
            need = set(BOARD)
            if op == "renew":
                assert (
                    active
                    and b["expiry"] == 32
                    and b["revenue"] > b["paid"]
                    and not b["escrow"]
                )
                s["expiry"] = 64
            elif op in ("pause_b", "pause_f", "pause_g"):
                assert phase in ("ACTIVE", "RESTRUCTURING")
                need = {dict(b=1, f=7, g=8)[op[-1]]}
                s["phase"] = "SUSPENDED"
            elif op == "resume":
                assert (
                    phase in ("SUSPENDED", "RESTRUCTURING")
                    and rev < b["expiry"]
                    and all(j["phase"] != "unknown" for j in jobs)
                )
                s["phase"] = "ACTIVE"
            elif op == "wind":
                assert phase != "WINDING_DOWN"
                s["phase"] = "WINDING_DOWN"
            elif op == "close":
                assert phase == "WINDING_DOWN" and not b["escrow"]
                quarter = cash[7] // 4
                s["distribution"] = [cash[7] - 2 * quarter, quarter, quarter]
                for a, n in zip((1, 5, 6), s["distribution"]):
                    move(7, a, n)
                s["generation"] = [g + 1 for g in gens]
                s["phase"] = "DISSOLVED"
            else:
                assert op == "advance" and (
                    active
                    or any(
                        j["phase"] == "reserved" and rev - j["opened"] < 4 for j in jobs
                    )
                )
        for t in rows:
            i, p, f, k = t
            if op in ("reserve", "authorize"):
                assert (
                    active
                    and len(jobs) < 16
                    and i < 64
                    and all(j["terms"][0] != i for j in jobs)
                )
                assert 10 <= p <= 18 and 6 <= f <= 10 and k in OWNER
                need.update(BOARD | {0, 12, OWNER[k]})
                move(0, None, p)
                move(7, 4, 1)
                move(7, None, f + 2)
                move(k, None, 2)
                assert cash[7] >= 4
                s["paid"] += 1
                s["spend"].append([rev + 1, f + 3])
                assert sum(a for r, a in s["spend"] if r > rev - 7) <= 39
                start = op == "authorize"
                jobs.append(
                    dict(
                        terms=t[:],
                        phase="started" if start else "reserved",
                        receipt="",
                        opened=rev + 1,
                        permit=rev + 1 if start else 0,
                        transferred=False,
                    )
                )
                continue
            j = next(x for x in jobs if x["terms"] == t)
            state = j["phase"]
            age = rev - j["opened"]
            if op == "transfer":
                assert (
                    phase == "ACTIVE"
                    and state == "reserved"
                    and age < 4
                    and k == 2
                    and len(rows) == 1
                )
                need.update([0, 1, 3, 9, 10])
                move(None, 2, 2)
                move(3, None, 2)
                j["terms"][3] = 3
                j["transferred"] = True
                s["phase"] = "RESTRUCTURING"
                for a in [2, 4]:
                    s["generation"][a] += 1
            elif op == "start":
                assert state == "reserved" and age < 4
                need.update([1, OWNER[k]])
                j.update(phase="started", permit=rev + 1)
            elif op in ("cancel", "expire"):
                assert state == "reserved" and (age >= 4 or op == "cancel")
                need.update([0, 1, 3, 9])
                if op == "cancel":
                    need.add(OWNER[k])
                move(None, 0, p)
                move(None, 7, f + 2)
                move(None, k, 2)
                j["phase"] = "cancelled"
            elif op == "uncertain":
                assert state == "started"
                need.update([3, 9])
                j["phase"] = "unknown"
                if phase != "WINDING_DOWN":
                    s["phase"] = "SUSPENDED"
            else:
                assert op in ("deliver", "settle", "complete")
                if op != "settle":
                    assert (
                        state in ("started", "unknown")
                        and len(rows) == 1
                        and j["permit"]
                    )
                    validkey(data)
                    need.update([3, 6, 7, 8, 9, OWNER[k]])
                    j.update(phase="delivered", receipt=data)
                if op != "deliver":
                    assert j["phase"] == "delivered"
                    need.update([0, 1])
                    move(None, 7, p)
                    move(None, k, f)
                    move(None, 5, 1)
                    move(None, 6, 1)
                    move(None, k, 2)
                    s["paid"] += f + 2
                    s["revenue"] += p
                    j["phase"] = "paid"
    exposed = [j["terms"] for j in jobs if j["phase"] not in ("paid", "cancelled")]
    assert len(set(t[3] for t in exposed)) == len(exposed)
    assert (
        sum(p + f + 4 for _, p, f, k in exposed) == s["escrow"]
        and sum(cash) + s["escrow"] == 300
    )
    assert sum(t[2] + 2 for t in exposed) <= 26
    assert (
        s["paid"] + sum(max(0, f + 2 - p) for _, p, f, k in exposed) <= 6 + s["revenue"]
    )
    assert need and (s["rev"] < 128 or s["phase"] == "DISSOLVED")
    if preview:
        return sorted(need)
    assert len(proof) == len(need)
    for k, sig in zip(sorted(need), proof):
        verify(s["keys"][k], "intent", cmd, sig)
    return s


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
    import goods

    expected = {j["terms"][0]: j for j in b["jobs"] if j["receipt"]}
    artifacts = load(folder / "receipts.json")
    assert set(artifacts) == set(map(str, expected))
    for i, j in expected.items():
        bundle = artifacts[str(i)]
        req = goods.request(i)
        assert (
            req == bundle["request"]
            and goods.digest(bundle["artifact"]) == j["receipt"]
        )
        assert goods.verify(req, bundle["artifact"]) == bundle["quality"]
        use = goods.consume(req, bundle["artifact"])
        assert use == bundle["consumption"]
        fact = [net, i, j["permit"], j["receipt"], use]
        verify(b["keys"][6], "consumed", fact, bundle["signature"])
    return b
