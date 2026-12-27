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
        b"LIBRA2/050/"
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
        generation=[0] * 3,
        revoked=[False] * 3,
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


def replay(b, pkt, now, net):
    cmd, sigs, who = pkt
    domain, expires, epoch, tick, op, rows, extra = cmd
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
        assert op == "open" and not rows and extra in ("live", "fixture")
        roles.update((0, 1, 2))
        v.update(
            mode=extra,
            deployment=domain,
            cash=[100] * 3 if extra == "fixture" else [240, 30, 30],
        )
    elif op == "tick":
        assert not rows and not extra and tick < 512
        roles.add(3)
        v["tick"] += 1
    elif op in ("rotate", "revoke"):
        x, k = extra.split("/")
        a = int(x)
        assert (
            not rows and 0 <= a < 3 and not b["revoked"][a] and len(b["retired"]) < 16
        )
        roles.add(7)
        v["retired"].append(b["keys"][a])
        v["generation"][a] += 1
        if op == "rotate":
            assert (
                k not in b["keys"] + b["gas"] + b["retired"]
                and len(bytes.fromhex(k)) == 32
                and int(k, 16)
            )
            roles.add(a)
            new.append(k)
            v["keys"][a] = k
        else:
            assert not k and sum(b["revoked"]) < 2
            v["revoked"][a] = True
    elif op == "vote":
        assert not rows and extra == str(b["rev"])
        roles.update((0, 1, 2))
    else:
        assert rows and not extra
        for t in rows:
            idx, a, s, version, lane, start, f, d, p, z = t
            assert (
                0 <= idx < 32
                and a in [0, 2]
                and 0 <= s < 32
                and 0 <= lane < 32
                and ((a == 0 and s < 31) or (a == 2 and s == 31 and not z))
            )
            if op == "reserve":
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
                    if q[4] == lane:
                        assert start - q[5] >= (5 if q[9] and z else 3)
                roles.update([a, 1])
                if z:
                    roles.add(2)
                debit(a, p)
                pay(2, p, p)
                income = [debit(a, f), debit(1, d)]
                v["version"][s] += 1
                v["jobs"].append(
                    dict(
                        terms=t,
                        phase="reserved",
                        paid=0,
                        applied=False,
                        penalized=False,
                        earned=income,
                    )
                )
                continue
            matches = [j for j in v["jobs"] if j["terms"] == t]
            assert len(matches) == 1
            j = matches[0]
            phase = j["phase"]
            u, w = j["earned"]
            dt = tick - start
            roles.add(6 if op == "apply" else 3)
            if op == "cut":
                assert phase == "reserved" and dt < 2
                j["phase"] = "primary"
            elif op == "expire_uncut":
                assert phase == "reserved" and dt >= 2
                pay(a, f, u)
                pay(1, d, w)
                j["phase"] = "uncut"
            elif op == "signed_exit_B":
                assert phase == "primary" and z and dt < 3
                roles.add(1)
                pay(a, d, d)
                j.update(phase="backup", penalized=True)
            elif op == "handoff":
                assert phase in ("primary", "unknown_B") and dt >= 3
                pay(1, d, w)
                j["phase"] = "backup" if z else "unfinished"
                if not z:
                    pay(a, f, u)
            elif op in ("unknown_B", "unknown_C"):
                assert phase == ("primary" if op == "unknown_B" else "backup")
                j["phase"] = op
            elif op in ("finish_B", "confirm_B"):
                if op == "finish_B":
                    assert phase == "primary" and dt < 3
                    roles.add(4)
                else:
                    assert phase == "unknown_B"
                pay(1, f + d, f + w)
                j.update(phase="accepted", paid=1)
            elif op in ("finish_C", "confirm_C"):
                if op == "finish_C":
                    assert phase == "backup" and dt < 5
                    roles.add(5)
                else:
                    assert phase == "unknown_C"
                pay(a, f - z, max(0, u - z))
                pay(2, z, z)
                j.update(phase="accepted", paid=2)
            elif op == "expire_cut":
                assert phase in ("backup", "unknown_C") and dt >= 5
                pay(a, f, u)
                j["phase"] = "unfinished"
            else:
                assert op == "apply" and phase == "accepted" and not j["applied"]
                j["applied"] = True
    for i in roles & {0, 1, 2, 4, 5}:
        assert not b["revoked"][i % 3]
    keys = [b["keys"][i] for i in sorted(roles)] + new
    assert len(sigs) == len(keys)
    for k, sig in zip(keys, sigs):
        verify(k, "intent", cmd, sig)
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
    effects = {}
    clocks = {}
    for key in ("plant", "consumer"):
        for entry, sig in load(folder / (key + ".json")):
            verify(b["keys"][3 if key == "plant" else 6], "effect", entry, sig)
            dep, tag, t, clock = entry
            assert (
                dep == net
                and clock <= b["tick"]
                and (key == "consumer") == (tag == "use")
            )
            assert (tag, t[0]) not in effects
            effects[tag, t[0]] = t
            clocks[tag, t[0]] = clock
            assert t[5] <= clock
            if tag in ("cut", "B", "C"):
                assert clock - t[5] < dict(cut=2, B=3, C=5)[tag]
    required = {}
    for j in b["jobs"]:
        t = j["terms"]
        i = t[0]
        if j["phase"] not in ("uncut", "reserved"):
            required["cut", i] = t
        if j["phase"] in ("backup", "unknown_C", "unfinished") or j["paid"] == 2:
            required["fence", i] = t
        if j["paid"]:
            required["B" if j["paid"] == 1 else "C", i] = t
            assert j["applied"]
            required["use", i] = t
        if j["phase"].startswith("unknown_") and (j["phase"][-1], i) in effects:
            required[j["phase"][-1], i] = t
    assert required == effects
    permits = folder / "permits.json"
    # Study deployments used the earlier signed plant journal. Only the second
    # profile exports the service's signed work request after a lost reply.
    if (
        native
        and bytes(cfg["anchor"]["policy"]).hex()
        != "d1681bc050ecda16e5d6d0242d27534bf33a1d5dc330462880b77080a7b5cb09"
    ):
        assert permits.exists()
    if permits.exists():
        work = {}
        for cmd, sig in load(permits):
            domain, end, epochs, tick, op, terms, extra = cmd
            assert op in ["finish_B", "finish_C"] and domain == net and not extra
            provider = 1 if op == "finish_B" else 2
            verify(b["keys"][3 + provider], "intent", cmd, sig)
            assert any(
                e["book"]["tick"] == tick
                and e["book"]["generation"] == epochs
                and not e["book"]["revoked"][provider]
                and e["time_us"] < end
                and all(
                    any(
                        j["terms"] == t
                        and j["phase"] == ("primary" if provider == 1 else "backup")
                        for j in e["book"]["jobs"]
                    )
                    for t in terms
                )
                for e in p[0]["events"]
            )
            for t in terms:
                k = (op[-1], t[0])
                assert clocks[k] == tick and effects[k] == t
                if k in work:
                    assert work[k] == cmd
                work[k] = cmd
        assert set(work) == {k for k in effects if k[0] in ("B", "C")}
    for e in p[0]["events"]:
        _, _, _, tick, op, orders, _ = e["packet"][0]
        action = {
            "cut": "cut",
            "signed_exit_B": "fence",
            "handoff": "fence",
            "finish_B": "B",
            "finish_C": "C",
            "apply": "use",
        }.get(op)
        for t in orders:
            if action:
                assert clocks[action, t[0]] == tick
            if op in ("confirm_B", "confirm_C"):
                assert clocks[op[-1], t[0]] <= tick
    return b


def mutations(folder):
    data = load(folder / "proof.json")

    def events(p):
        return p[0]["events"]

    def redirect(p):
        cash = events(p)[-1]["book"]["cash"]
        cash[0] -= 1
        cash[2] += 1

    def double(p):
        events(p).append(events(p)[-1])

    def ownership(p):
        events(p)[1]["packet"][0][5][0][1] = 2

    def phantom(p):
        events(p)[1]["book"]["jobs"][0]["applied"] = True

    def stale(p):
        events(p)[1]["packet"][0][2][1] += 1

    def noapproval(p):
        events(p)[1]["packet"][1].pop()

    def domain(p):
        events(p)[1]["packet"][0][0] = "00" * 32

    def deadline(p):
        events(p)[1]["packet"][0][1] = events(p)[1]["time_us"]

    def steal(p):
        events(p)[-1]["book"]["keys"][0] = events(p)[-1]["book"]["keys"][1]

    def stock(p):
        events(p)[-1]["book"]["version"][0] = 0

    for m in [
        redirect,
        double,
        ownership,
        phantom,
        stale,
        noapproval,
        domain,
        deadline,
        steal,
        stock,
    ]:
        q = copy.deepcopy(data)
        m(q)
        try:
            audit(folder, q)
        except (AssertionError, BadSignatureError):
            continue
        raise RuntimeError("accepted " + m.__name__)
    return 10


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("audit requires assertions")
    for f in map(Path, sys.argv[1:]):
        b = audit(f)
        print(f.name, b["rev"], b["cash"], b["escrow"], len(b["jobs"]))
