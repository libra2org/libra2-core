"""Small state space for delayed broadcast, rollback and lawful replacement."""

from dataclasses import dataclass, replace
from collections import deque
import json


@dataclass(frozen=True)
class State:
    chain: str = "possible"
    knowledge: str = "unknown"
    program: int = 0
    grade: int = 1
    released: int = 0
    spent: int = 0
    gas: int = 0
    consumed: int = 0
    award: int = 0
    paid: int = 0

    def move(self, op):
        chain = self.chain
        if op == "replace" and not self.program:
            return replace(self, program=1)
        if op == "rotate" and self.grade == 1:
            return replace(self, grade=2)
        if op == "forget":
            return replace(self, knowledge="unknown")
        if op == "final-proof":
            return replace(self, knowledge=chain)
        if (
            op == "release"
            and self.knowledge in ("expired", "aborted")
            and chain == self.knowledge
            and not self.released
        ):
            return replace(self, released=1)
        if op == "commit" and chain == "possible":
            return replace(self, chain="open", spent=1, gas=1)
        if op == "abort" and chain == "possible":
            return replace(self, chain="aborted", gas=1)
        if op == "expiry-proof" and chain == "possible":
            return replace(self, chain="expired")
        if op == "cut" and chain == "open":
            return replace(self, chain="delivered", consumed=1)
        if op == "refund" and chain == "open":
            return replace(self, chain="refund", award=1)
        if op in ("resolve", "consume") and chain == "delivered":
            return replace(self, chain="paid", paid=1, award=int(op == "resolve"))
        if op == "damage" and chain == "open":
            return replace(self, chain="refund", award=1, consumed=1)
        return None


def run():
    q = deque([State()])
    seen = set()
    good = denied = 0
    while q:
        s = q.popleft()
        if s in seen:
            continue
        seen.add(s)
        assert not (s.released and (s.spent or s.chain == "possible"))
        assert s.paid <= s.consumed <= s.spent <= s.gas <= 1 and s.award <= s.spent
        assert s.grade <= 2
        for (
            op
        ) in "forget replace rotate final-proof release commit abort expiry-proof cut refund resolve consume damage".split():
            n = s.move(op)
            if n is None:
                denied += 1
                continue
            assert all(
                getattr(n, k) >= getattr(s, k)
                for k in (
                    "award",
                    "paid",
                    "consumed",
                    "gas",
                    "spent",
                    "released",
                    "grade",
                )
            )
            good += 1
            q.append(n)
    assert {s.chain for s in seen} == set(
        "possible expired aborted open delivered refund paid".split()
    )
    return dict(states=len(seen), edges=good, denied=denied)


if __name__ == "__main__":
    print(json.dumps(run()))
