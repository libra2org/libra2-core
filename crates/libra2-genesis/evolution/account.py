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
        b"LIBRA2/090/"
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
        org=0,
        closed=0,
        earnings=0,
        paused=False,
        distributions=[],
        phase="NEW",
        jobs=[],
    )


BOARD = {2, 7, 8}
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
    assert payer == 0 and 0 <= rev == b["rev"] < 256 and now < end <= now + 120000000
    assert net == dep and gens == b["generation"] and charter == b["charter"]
    assert not rev or b["deployment"] == net
    validkey(net)

    assert rev < 120 or op in (
        "start",
        "cancel",
        "deliver",
        "pay",
        "dispute",
        "resume",
        "wind",
        "close",
    )
    assert type(rows) == list and len(rows) <= 2
    assert all(
        type(t) == list
        and len(t) == 10
        and all(type(x) == int and 0 <= x <= 65535 for x in t)
        for t in rows
    )
    assert [t[1] for t in rows] == sorted(set(t[1] for t in rows))
    assert type(data) == str and bool(data) == (op in ("enroll", "bind", "reserve"))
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
        assert not rows and op == ("enroll" if not rev else "fund")
        if not rev:
            add = json.loads(data)
            assert len(add) == 6 and json.dumps(add, separators=(",", ":")) == data
            assert digest("admission", add).hex() == b["admission"]
            for k in add:
                validkey(k)
            s["keys"] += add
            assert len(set(s["keys"] + s["gas"])) == 17 and not set(add) & set(
                s["committee"]
            )
            s["deployment"] = net
        need = {0, 1, 2, 7, 8, 10, 12} if not rev else {0, 1, 2}
        s["phase"] = "OPEN" if rev == 4 else "ENROLLING"
        alloc = [110, 110, 30, 20, 10, 10, 10, 0]
        cash[:] = alloc[: rev + 3] + [sum(alloc[rev + 3 :])]
        s["retained"] = [0] * len(cash)
    elif not rows:
        need = set(BOARD)
        if op == "form":
            assert (
                phase == "OPEN" and not b["paused"] and b["closed"] < 8 and cash[7] == 0
            )
            for member in (2, 5, 6):
                move(member, 7, 2)
            s.update(org=s["closed"] + 1, phase="ACTIVE", earnings=0)
            for i in (5, 6):
                s["generation"][i] += 1
        elif op == "wind":
            assert phase == "ACTIVE"
            s["phase"] = "WINDING"
        elif op == "close":
            assert phase == "WINDING" and all(
                j["terms"][9] != b["org"] or j["phase"] in ("paid", "cancelled")
                for j in jobs
            )
            q = cash[7] // 3
            amounts = [cash[7] - 2 * q, q, q]
            for member, n in zip((2, 5, 6), amounts):
                move(7, member, n)
            s["distributions"].append(amounts)
            s.update(closed=b["org"], org=0, phase="OPEN")
        else:
            assert (op, b["paused"]) in [("pause", False), ("resume", True)]
            s["paused"] = op == "pause"
            if s["paused"]:
                need = {7}
    elif op in ("bind", "reserve"):
        validkey(data)
        stock, org = rows[0][8:]
        assert not s["paused"] and stock and all(j["terms"][8] != stock for j in jobs)
        if org:
            assert phase == "ACTIVE" and s["org"] == org
            need.update(BOARD)
        assert sum(t[2] * t[3] for t in rows) <= 120
        if len(rows) == 2:

            def dimensions(t):
                return [
                    (w, h)
                    for w, h in [t[2:4], t[2:4][::-1]][: 1 + t[6]]
                    if w <= 12 and h <= 10
                ]

            assert max(t[5] for t in rows) >= 3
            assert any(
                a + c <= 12 or b + d <= 10
                for a, b in dimensions(rows[0])
                for c, d in dimensions(rows[1])
            )
        for t in rows:
            i, a, w, h, m, d, r, p, k, g = t
            assert (
                a < 2
                and w * h
                and r < 2
                and ((w <= 12 and h <= 10) or (r and h <= 12 and w <= 10))
            )
            assert 2 <= d <= 100 and m == rows[0][4] < 16 and (k, g) == (stock, org)
            assert all(j["terms"][0] != i for j in jobs) and len(jobs) < 32
            assert p in ([5] if len(rows) == 2 else [9, 10])
            move(a, None, p)
            assert cash[a] >= 4
            need.update([a, 2, 3, 9])
            if p == 10:
                need.add(10)
            jobs.append(
                dict(
                    terms=t[:],
                    artifact=data,
                    permit=s["rev"] if op == "bind" else 0,
                    phase="started" if op == "bind" else "reserved",
                )
            )
    else:
        sheet = rows[0][8]
        group = [j for j in jobs if j["terms"][8] == sheet]
        if op in ("start", "cancel"):
            assert len(group) == len(rows)
        for t in rows:
            j = next(j for j in group if t == j["terms"])
            a, p, g = t[1], t[7], t[9]
            state = j["phase"]
            if op == "dispute":
                assert state in ("started", "delivered")
                need.add(a)
                j["phase"] = "disputed"
                continue
            need.update([2, 3, 9])
            if op == "deliver":
                assert state == "started"
                j["phase"] = "delivered"
                continue
            need.add(a)
            if op == "pay":
                assert state in ("started", "delivered", "disputed") and j["permit"]
                if g:
                    assert g == s["org"]
                    move(None, 7, 1)
                    s["earnings"] += 1
                if p == 10:
                    need.add(10)
                    move(None, 3, 1)
                move(None, 2, p - int(bool(g)) - int(p == 10))
                j["phase"] = "paid"
            else:
                assert state == "reserved"
                if op == "cancel":
                    move(None, a, p)
                    j["phase"] = "cancelled"
                else:
                    assert (
                        op == "start"
                        and not s["paused"]
                        and (not g or phase == "ACTIVE")
                    )
                    j.update(phase="started", permit=s["rev"])
    assert (
        s["escrow"]
        == sum(j["terms"][7] for j in jobs if j["phase"] not in ("paid", "cancelled"))
        <= 40
    )
    assert sum(cash) + s["escrow"] == 300 and need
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

    expected = {str(j["terms"][0]): j for j in b["jobs"] if j["phase"] == "paid"}
    receipts = load(folder / "receipts.json")
    assert receipts.keys() == expected.keys()
    for k, j in expected.items():
        t = j["terms"]
        item = receipts[k]
        rows = [q["terms"][:7] for q in b["jobs"] if q["terms"][8] == t[8]]
        assert rows == item["rows"]
        art = item["artifact"]
        assert (
            digest("artifact", art).hex() == j["artifact"]
            and goods.verify(rows, art)["sheets"] == 1
        )
        use = goods.consume(rows, art, t[1])
        assert use == item["use"]
        verify(
            b["keys"][t[1]],
            "used",
            [net, t, j["permit"], j["artifact"], use],
            item["signature"],
        )
    for k, item in load(folder / "local.json").items():
        row = item["row"]
        assert str(row[0]) == k and all(j["terms"][0] != row[0] for j in b["jobs"])
        assert goods.consume([row], item["artifact"], row[1]) == item["use"]
        verify(b["keys"][row[1]], "local", [net, row, item["use"]], item["signature"])
    return b
