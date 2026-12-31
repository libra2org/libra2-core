"""Pure industry decisions and bounded manufacturing witnesses. Integer test octas."""

import hashlib

ZERO = "0" * 64
CLIENTS = ("east", "west")
PRIMES = ("forge", "mill")
SHOPS = ("finish", "trim", "entrant")
FIRMS = CLIENTS + PRIMES + SHOPS
ROLES = {n: i for i, names in enumerate((CLIENTS, PRIMES, SHOPS), 1) for n in names}
ROUTES = {n: PRIMES if n in CLIENTS else SHOPS if n in PRIMES else () for n in FIRMS}
OPERATORS = ("publisher", "registry", "steward", "keeper", "heir")
WORKERS = tuple(n + "-" + s for n in FIRMS for s in ROUTES[n])
ACTORS = OPERATORS + FIRMS + WORKERS
LIMIT = 1_000_000


def check(value, reason="invalid industry record"):
    if not value:
        raise ValueError(reason)


def serial(pin, worker, lot, parent, seller):
    return hashlib.sha256(
        b"industry/v1"
        + b"".join(bytes.fromhex(h) for h in (pin, worker, parent, seller))
        + lot.to_bytes(8, "little")
    ).hexdigest()


def witness(stage, a, b):
    check(type(a) == type(b) == int and a >= 10 and b >= 10 and a + b <= 92)
    if stage == 1:
        return a + 2, b + 4
    if stage == 2:
        return a, b
    check(stage == 3)
    return a, a + b


def use_product(cut, finish, assembly):
    """Consumer receives three committed witnesses, including the joining coordinate."""
    check(cut["state"] == finish["state"] == assembly["state"] == 4)
    check([x["stage"] for x in (cut, finish, assembly)] == [1, 2, 3])
    check(assembly["parent"] == finish["id"] and finish["parent"] == cut["id"])
    check(
        cut["root"]
        == assembly["root"]
        == finish["owner"]
        == assembly["owner"]
        == cut["owner"]
    )
    check(cut["supplier"] == finish["root"] == assembly["supplier"])
    a, b = cut["a"], cut["b"]
    check(
        all(
            (q["a"], q["b"], q["lot"]) == (a, b, cut["lot"]) for q in (finish, assembly)
        )
    )
    u, v = cut["result"], cut["right"]
    check(u - 2 == finish["result"] == a and v - 4 == finish["right"] == b)
    joint, end = assembly["result"], assembly["right"]
    check(10 <= joint == a and 10 <= end - joint == b and u + v + 2 <= 100)
    rail = [0] * end
    for lo, hi, part in [(0, joint, 1), (joint, end, 2)]:
        for cell in range(lo, hi):
            check(rail[cell] == 0)
            rail[cell] = part
    check(rail.count(1) == a and rail.count(2) == b)
    return dict(
        product=assembly["id"],
        owner=assembly["owner"],
        lot=assembly["lot"],
        raster=bytes(rail).hex(),
        useful=end,
        offcut=100 - u - v - 2,
        kerf=2,
        scrap=6,
    )


def tariff(role, cost):
    # Each seller posts a firm, bounded ask. Its basis stays in the actor home.
    if role == 1:
        return [0, 0]
    margin = cost // 6
    return [cost + margin + 40000, 120000 + cost // 8 if role == 2 else 0]


def shortlist(offers, ceiling, capacity, history):
    bids = []
    for key, price in offers.items():
        check(type(price) == int and price >= 0)
        wins, misses = history.get(key, (0, 0))
        penalty = 80000 * misses // (wins + misses + 1)
        if price <= capacity and price + penalty <= ceiling:
            bids.append((price + penalty, key))
    return min(bids)[1] if bids else None


def sample(seed, i, actor):
    return int.from_bytes(
        hashlib.sha256(f"{seed}/{i}/{actor}".encode()).digest()[:8], "big"
    )


def demand(seed, shift, customer):
    v = sample(seed, shift, customer)
    a = 30 + v % 26
    b = 20 + (v // 26) % (93 - a - 20)
    return dict(
        lot=shift,
        a=a,
        b=b,
        local=295000 + v // 1000 % 320001,
        value=355000 + v // 10000000 % 345001,
    )


def normalize(data):
    m = {}
    for k, v in data.items():
        if isinstance(v, str):
            m[k] = v[2:].zfill(64) if v.startswith("0x") else int(v)
        elif isinstance(v, list):
            m[k] = [normalize(i) for i in v]
        elif isinstance(v, dict):
            m[k] = int(v["value"])
        else:
            m[k] = v
    return m
