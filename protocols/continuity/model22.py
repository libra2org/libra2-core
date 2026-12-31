"""Independent escrow specification. No chain or wallet dependencies."""

from dataclasses import dataclass, replace
from collections import deque
import random


@dataclass(frozen=True)
class Book:
    cash: int = 1_000_000
    used: int = 0
    lock: int = 0
    calls: int = 0
    sales: int = 0
    fees: int = 0
    awards: int = 0
    state: str = "idle"

    def apply(self, action, price=200000, fee=60000, parent=0):
        s = self.state
        if action == "book" and s == "idle":
            if any(type(i) != int for i in [price, fee, parent]) or not (
                120000 <= price <= 450000 and 0 <= fee <= 200000 and parent >= 0
            ):
                return
            total = price + fee
            if total > min(
                self.cash, 1000000 - self.used, 3000000 - parent - self.used
            ):
                return
            return replace(
                self,
                cash=self.cash - total,
                lock=price,
                calls=fee,
                used=self.used + total,
                state="open",
            )
        if action in ("deliver", "damage") and s == "open":
            return replace(self, state=action)
        if action == "mature" and s in ("open", "deliver", "damage"):
            return replace(self, state="due" if s == "deliver" else "refund")
        if (
            action == "self"
            and s == "deliver"
            or action in ("primary", "backup", "public")
            and s in ("refund", "due")
        ):
            reward = self.calls if action in ("primary", "backup") else 0
            paid = self.lock if s != "refund" else 0
            toll = 40000 if paid else 0
            return Book(
                self.cash + self.calls - reward + self.lock - paid,
                self.used,
                0,
                0,
                self.sales + paid - toll,
                self.fees + toll,
                self.awards + reward,
                "terminal",
            )
        if action == "next" and s == "terminal":
            return replace(self, state="idle")

    def verify(self, start=1000000):
        if (
            self.cash + self.lock + self.calls + self.sales + self.fees + self.awards
            != start
            or not 0 <= self.used <= 1000000
            or self.cash < 0
        ):
            raise ArithmeticError(self)


def test():
    a = Book(cash=260000).apply("book")
    assert a.cash == 0 and Book(cash=259999).apply("book") is None
    assert Book().apply("book", parent=2740001) is None and Book().apply(
        "book", parent=2740000
    )
    assert not any(Book().apply("book", fee=x) for x in (True, None, "2", -1, 2**64))
    b = a.apply("deliver").apply("mature").apply("primary")
    assert (b.sales, b.fees, b.awards - 51000, b.awards - 63000) == (
        160000,
        40000,
        9000,
        -3000,
    )
    assert a.apply("mature").apply("backup").cash == 200000
    assert a.apply("deliver").apply("self").cash == 60000
    assert 369061 - 261878 == 107183 and 1845361 - 1409861 == 435500
    actions = "book deliver damage mature self primary backup public next".split()
    q = deque([Book()])
    seen = set()
    good = bad = 0
    while q:
        s = q.popleft()
        if s in seen:
            continue
        s.verify()
        seen.add(s)
        for op in actions:
            n = s.apply(op)
            if n:
                good += 1
                assert n.used >= s.used and n.awards - s.awards <= s.calls
                q.append(n)
            else:
                bad += 1
    rng = random.Random(22)
    for _ in range(1000):
        s = Book()
        for _ in range(100):
            n = s.apply(
                rng.choice(actions),
                rng.randint(120000, 450000),
                rng.randint(0, 200000),
                rng.randint(0, 2600000),
            )
            if n:
                n.verify()
                s = n
    print(
        len(seen),
        good,
        bad,
        "states, transitions, rejections; 100000 randomized attempts",
    )


if __name__ == "__main__":
    test()
