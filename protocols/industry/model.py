"""Exhaustive small industrial contract model. No transaction or proof reader imports."""

from dataclasses import dataclass, replace
from collections import deque, Counter
import json


@dataclass(frozen=True)
class Book:
    step: int = 0
    phase: str = "idle"
    # customer, prime, specialist, office
    balances: tuple = (1200, 0, 0, 0)
    gross: tuple = (0, 0)
    escrow: int = 0
    consumed: int = 0
    generation: int = 1
    switched: bool = False


ACTIONS = (
    "book",
    "duplicate",
    "deliver",
    "damaged",
    "hold",
    "accept",
    "expire",
    "resolve",
    "replace",
    "stale",
    "rotate",
)


def apply(b, op):
    phase = b.phase
    if op == "rotate" and b.generation == 1:
        return replace(b, generation=2)
    if b.step == 3:
        return
    payer = (0, 1, 0)[b.step]
    seller = (1, 2, 1)[b.step]
    n = (360, 200, 300)[b.step]
    money = list(b.balances)
    used = list(b.gross)
    if (
        op == "book"
        and phase == "idle"
        and money[payer] >= n
        and used[payer] + n <= 1000
    ):
        money[payer] -= n
        used[payer] += n
        return replace(
            b, phase="open", escrow=n, balances=tuple(money), gross=tuple(used)
        )
    if phase == "open" and op in ("deliver", "damaged"):
        return replace(
            b, phase="valid" if op == "deliver" else "bad", consumed=b.consumed + 1
        )
    if op == "hold" and phase in ("bad", "valid"):
        return replace(b, phase="held-" + phase)
    if op == "replace" and phase == "released" and b.step == 1 and not b.switched:
        return replace(b, phase="idle", switched=True)
    if (op == "expire" and phase == "open") or (
        op == "resolve" and phase in ("bad", "held-bad")
    ):
        money[payer] += n
        return replace(
            b,
            phase="released" if phase == "open" else "scrapped",
            balances=tuple(money),
            escrow=0,
        )
    if (op == "accept" and phase == "valid") or (
        op == "resolve" and phase in ("valid", "held-valid")
    ):
        money[seller] += n - 40
        money[3] += 40
        return replace(
            b, phase="idle", escrow=0, balances=tuple(money), step=b.step + 1
        )


def explore():
    start = Book()
    queue = deque([start])
    seen = {start}
    totals = Counter()
    while queue:
        b = queue.popleft()
        if (
            sum(b.balances) + b.escrow != 1200
            or min(b.balances) < 0
            or max(b.gross) > 1000
        ):
            raise ValueError(b)
        if b.step == 3 and (b.balances != (540, 380, 160, 120) or b.consumed != 3):
            raise ValueError(b)
        for action in ACTIONS:
            child = apply(b, action)
            if child is None:
                totals["rejected"] += 1
                continue
            if child.consumed < b.consumed or any(
                x < y for x, y in zip(child.gross, b.gross)
            ):
                raise ValueError("resurrected inventory or spending limit")
            totals["edges"] += 1
            if child not in seen:
                seen.add(child)
                queue.append(child)
    if not any(b.switched and b.step == 3 for b in seen):
        raise ValueError("no completion via substitute")
    return dict(states=len(seen), actions=len(ACTIONS), unit="1000 octas", **totals)


if __name__ == "__main__":
    print(json.dumps(explore()))
