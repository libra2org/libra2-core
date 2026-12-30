"""Worst-case commitment calendar in test octas. Expected income is never an input."""

from common import require
from itertools import product


def calendar(m):
    books = {}
    for j, r in enumerate(m["items"]):
        if 1 <= r["state"] <= 9:
            d = r["until"]
            b = books.setdefault(
                d,
                dict(
                    minimum=0,
                    maximum=0,
                    conditional=0,
                    verification=0,
                    rights=[],
                    fees=0,
                ),
            )
            b["rights"].append(9 * m["period"] + j)
            b["maximum"] += r["price"] + r["fee"]
            if r["kind"] == 2 and r["state"] < 4:
                b["conditional"] += r["price"]
            if r["state"] >= 9:
                b["minimum"] += r["price"] + r["fee"]
            b["fees"] += r["fee"]
            b["verification"] += 50000
    require(sum(v["maximum"] for v in books.values()) == m["escrow"])
    return dict(
        tick=m["tick"],
        period=m["period"],
        buckets=books,
        bond=m["bonds"],
        unencumbered=m["cash"] - 3200000,
        claim=m["claim"],
        realized=m["earned"],
        escrow=m["escrow"],
        capacity=[min(5 - v.bit_count(), x) for x, v in zip(m["stock"], m["busy"])],
    )


def approve(cash, quotes, balance, gas, current, generation, suspended):
    if suspended or current != generation or gas < 1000000:
        return False
    if not 0 < len(quotes) <= 9 or any(
        not (220000 <= p <= 650000 and 0 <= f <= 50000) for p, f in quotes
    ):
        return False
    return cash >= 3200000 + sum(
        (p + f) // 8 for p, f in quotes
    ) and balance >= 3200000 + gas + sum(p + f for p, f in quotes)


def tests():
    q = [(650000, 50000)] * 9
    require(approve(4000000, q, 10500000, 1000000, 1, 1, False))
    for args in [
        (3987499, q, 10500000, 1000000, 1, 1, False),
        (4000000, q, 10499999, 1000000, 1, 1, False),
        (4000000, q, 10500000, 999999, 1, 1, False),
        (4000000, q, 10500000, 1000000, 0, 1, False),
        (4000000, q, 10500000, 1000000, 1, 1, True),
        (8000000, q + q, 30000000, 1000000, 1, 1, False),
    ]:
        require(not approve(*args))
    for flags in product([False, True], repeat=9):
        earned = sum(f + p * exercise for (p, f), exercise in zip(q, flags))
        returned = sum(p for (p, _), exercise in zip(q, flags) if not exercise)
        require(earned + returned == 6300000)
    print("512 option outcomes and six funding, gas, scope and suspension refusals")


if __name__ == "__main__":
    tests()
