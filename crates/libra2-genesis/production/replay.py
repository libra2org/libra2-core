"""Independent receipt checker. No calls to the planner or VM reducer."""

import hashlib, json, sys
from pathlib import Path
from nacl.signing import VerifyKey


def read(p):
    return json.loads(p.read_bytes())


def message(tag, data):
    return hashlib.sha256(
        b"LIBRA2/040/"
        + tag.encode()
        + bytes(1)
        + json.dumps(data, separators=(",", ":")).encode()
    ).digest()


def blank(size):
    return dict(stock=[0] * size, cutter=0, finish=[0, 0], products=[], wip=[])


def reserve(inv, lot):
    s, x, t, parts = lot
    assert 0 <= s < len(inv["stock"]) and 1 <= t <= 60 and 1 <= len(parts) <= 3
    assert inv["stock"][s] == x and not inv["cutter"] >> t & 1
    inv["cutter"] += 1 << t
    seen = {p[0] for p in inv["products"] + inv["wip"]}
    for oid, b, w, r, d, mask, f, h, fee in parts:
        assert oid not in seen and 0 <= oid < 64 and 0 <= b < 3
        assert 0 <= r <= t < h < d <= 63 and f in [1, 2] and mask in [f, 3]
        assert 1 <= fee <= 5 and 1 <= w <= 10 and not inv["finish"][f - 1] >> h & 1
        assert set(range(x, x + w)) <= set(range(10))
        x += w
        inv["finish"][f - 1] += 1 << h
        seen.add(oid)


def consume(inv, lot):
    for p in lot[3]:
        inv["stock"][lot[0]] += p[2]
        inv["wip"].append(p)


def verify(out):
    data = read(out / "proof.json")
    config = read(out / "deployment.json")
    assert len(data) == 8 and data[0]["anchor"] == config["anchor"]
    deployment = message("deployment", config["anchor"]).hex()
    keys = [[bytes(k) for k in x["roles"]] for x in config["charter"]["founders"]]
    cash = [300, 0, 0]
    income = [0, 0, 0]
    seq = [0, 0, 0]
    inv = blank(2)
    active = None
    escrow = 0
    surveyed = [False] * 2
    shift = 0
    last = 0
    gross = [0] * 3

    def debit(i, amount):
        nonlocal escrow
        assert amount <= cash[i]
        retained = min(amount, income[i])
        income[i] -= retained
        cash[i] -= amount
        escrow += amount
        return retained

    def pay(i, amount, retained=None):
        nonlocal escrow
        assert escrow >= amount
        escrow -= amount
        cash[i] += amount
        income[i] += amount if retained is None else retained

    for revision, e in enumerate(data[0]["events"], 1):
        c, sigs = e["packet"]
        net, rev, i, g, p, end, action = c
        now = e["time_us"]
        assert (
            last < e["version"] and 0 <= i < 3 and p == i and rev == revision and g == 0
        )
        assert now < end <= now + 30000000 and net == deployment and len(action) == 1
        last = e["version"]
        seq[p] += 1
        op, x = next(iter(action.items()))
        required = [(i, int(op in ["Cut", "Finish"]))]
        if op == "Activate":
            assert rev == 1 and x == net
            required = [(j, 0) for j in range(3)]
        elif op == "Survey":
            j, grid = x
            assert not i and j in (1, 2) and not surveyed[j - 1] and len(grid) == 100
            for k, v in enumerate(grid):
                w, n = k % 10 + 1, k // 10 + 1
                bins = next(b for b in range(1, 11) if (10 // w) * b >= n)
                assert v == (bins if j == 1 else 10 * bins - n * w)
            required.append((j, 1))
            debit(0, 100)
            pay(j, 100)
            surveyed[j - 1] = True
        elif op == "Hold":
            lot, d = x
            assert not active and i == 0 and now < d <= end and not shift
            reserve(inv, lot)
            required = [
                (j, 0)
                for j in sorted({0} | {part[a] for part in lot[3] for a in [1, 6]})
            ]
            inc = [debit(part[1], 1 + part[8]) for part in lot[3]]
            active = dict(lot=lot, deadline=d, cut=False, done=[], income=inc)
        elif op == "Cut":
            assert i == 0 and now < x == active["deadline"] and not active["cut"]
            consume(inv, active["lot"])
            active["cut"] = True
            active["income"] = [max(v - 1, 0) for v in active["income"]]
            pay(0, len(active["lot"][3]))
        elif op == "Finish":
            oid, width = x
            part = next(v for v in inv["wip"] if v[0] == oid)
            assert part in active["lot"][3] and part[6] == i and part[2] == width
            assert active["cut"] and now < active["deadline"]
            inv["wip"].remove(part)
            inv["products"].append(part)
            pay(i, part[8])
            active["done"].append(oid)
            if len(active["done"]) == len(active["lot"][3]):
                active = None
        elif op == "Expire":
            assert now >= x == active["deadline"]
            if not active["cut"]:
                inv["cutter"] -= 1 << active["lot"][2]
            for j, part in enumerate(active["lot"][3]):
                if part[0] in active["done"]:
                    continue
                inv["finish"][part[6] - 1] -= 1 << part[7]
                pay(part[1], part[8] + int(not active["cut"]), active["income"][j])
            active = None
        elif op == "Rescue":
            oid, f, h, d = x
            part = next(v for v in inv["wip"] if v[0] == oid)
            assert not active and now < d <= end and part[1] == i and part[5] in (f, 3)
            assert part[7] <= h < part[4] and not inv["finish"][f - 1] >> h & 1
            if i != f:
                required.append((f, 0))
            inv["finish"][f - 1] += 1 << h
            part[6:8] = [f, h]
            active = dict(
                lot=[255, 0, 0, [part]],
                cut=True,
                deadline=d,
                done=[],
                income=[debit(i, part[8])],
            )
        elif op == "Shift":
            n, size, lots, seal = x
            assert n == shift + 1 and 1 <= size <= 32 and not active and len(lots) <= 32
            bundle = read(out / f"shift-{n}.json")
            assert (
                message("shift", bundle).hex() == seal
                and bundle["lots"] == lots
                and bundle["stock"] == size
            )
            required = [(j, k) for j in range(3) for k in range(2)]
            shift = n
            inv = blank(size)
            gross = [0] * 3
            for lot in lots:
                reserve(inv, lot)
                for part in lot[3]:
                    debit(part[1], 1 + part[8])
                consume(inv, lot)
                for part in lot[3]:
                    assert part[:6] == bundle["jobs"][part[0]][:6]
                    inv["wip"].remove(part)
                    inv["products"].append(part)
                    pay(0, 1)
                    pay(part[6], part[8])
                    gross[0] += 1
                    gross[part[6]] += part[8]
            assert sum(cash) == 300
            cash = [100] * 3
            income = [min(100, v) for v in income]
        else:
            raise ValueError("unexpected action")
        assert len(required) == len(sigs)
        for (a, k), sig in zip(required, sigs):
            VerifyKey(keys[a][k]).verify(message("intent", c), bytes.fromhex(sig))
        b = e["book"]
        assert sum(cash) + escrow == 300 and all(
            0 <= y <= x for x, y in zip(cash, income)
        )
        assert sum(inv["stock"]) == sum(v[2] for v in inv["wip"] + inv["products"])
        assert b["active"] == active and b["inventory"] == inv and b["escrow"] == escrow
        assert b["cash"] == cash and b["retained"] == income and b["sequence"] == seq
        assert b["shift"] == shift and b["gross"] == gross and b["surveyed"] == surveyed
        assert (
            b["delegates"] == [0, 1, 2]
            and len(b["members"]) == 3
            and b["deployment"] == net
        )
        assert b["rev"] == rev <= 512 and b["preference"] == 0
        # These exercise traces permit no membership amendments. Reconcile
        # quota use from the signed calls, independently of the book counters.
        for j, member in enumerate(b["members"]):
            assert member["root"] == j and member["generation"] == 0
            assert member["status"] == "active" and member["until"] == 512
            assert member["calls"] == seq[j] <= 500
            assert member["buy"] == keys[j][0].hex()
            assert member["work"] == keys[j][1].hex()
        if active:
            pending = [p for p in active["lot"][3] if p[0] not in active["done"]]
            assert rev + len(pending) + int(not active["cut"]) <= 512
            assert seq[2] + sum(p[6] == 2 for p in pending) < 500
    assert active is None and escrow == 0 and data[0]["terminal"] == b
    assert sorted(row["replica"] for row in data[1:]) == list(range(7))
    assert all(
        row["verified"] == rev
        and row["power"] == 70
        and row["threshold"] == 47
        and row["cash"] == cash
        for row in data[1:]
    )
    if not shift:
        for p in inv["products"]:
            used = read(out / f"s{p[1]}-done-0-{p[0]}")
            assert used["part"] == p and used["applied_area"] == 10 * p[2]
    return rev


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("checks required")
    for path in map(Path, sys.argv[1:]):
        print(path.name, verify(path))
