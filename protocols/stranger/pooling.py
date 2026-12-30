"""Digital cutting pilot. Separated jobs, signed grants, slot reservations and material accounting."""

from dataclasses import dataclass, asdict
from pathlib import Path
import os, secrets
from channel import Key, public, word, encode, require, digest, save, Ed25519PublicKey
from cryptography.exceptions import InvalidSignature


@dataclass(frozen=True)
class Job:
    owner: str
    length: int
    deadline: int
    grade: str = "S"
    released: int = 1
    machine: str = "lane1"
    version: int = 1
    quantity: int = 1
    rotate: bool = False
    custody: str = "depot"


def propose(jobs, bar, slot, nonce):
    jobs = sorted(jobs, key=lambda x: x.length, reverse=True)
    offset = 0
    rows = []
    for j in jobs:
        rows.append(
            dict(
                job=asdict(j), start=offset, share=100000 // len(jobs), lossLimit=100000
            )
        )
        offset += j.length + 2
    require(offset <= 100, "infeasible")
    return dict(
        profile="pool19",
        pin=nonce,
        bar=bar,
        slot=slot,
        expiry=slot,
        rows=rows,
        offcut=jobs[0].owner,
    )


def validate(plan, approvals, books, now):
    require(1 <= len(plan["rows"]) <= 2 and now <= plan["expiry"] == plan["slot"])
    occupied = set()
    owners = set()
    for x in plan["rows"]:
        job = x["job"]
        k = job["owner"]
        require(
            k not in owners
            and job == asdict(books[k])
            and job["quantity"] == 1
            and not job["rotate"]
        )
        owners.add(k)
        require(job["released"] <= plan["slot"] <= job["deadline"])
        require(
            (job["grade"], job["machine"], job["custody"]) == ("S", "lane1", "depot")
        )
        require(x["share"] * len(plan["rows"]) == 100000 and x["lossLimit"] == 100000)
        part = set(range(x["start"], x["start"] + job["length"] + 2))
        require(
            part and min(part) >= 0 and max(part) < 100 and occupied.isdisjoint(part)
        )
        occupied.update(part)
        require(k in approvals)
        Ed25519PublicKey.from_public_bytes(word(k)).verify(
            bytes.fromhex(approvals[k]), encode(plan)
        )
    require(plan["offcut"] in owners)
    return 100 - len(occupied)


class Factory:
    def __init__(self, books):
        self.books = books
        self.consumed = set()
        self.stock = {"B1", "B2", "B3", "B4"}
        self.calendar = {}
        self.lock = {}
        self.cuts = []

    def reserve(self, p, s, t):
        leftover = validate(p, s, self.books, t)
        bar, slot = p["bar"], p["slot"]
        owners = {r["job"]["owner"] for r in p["rows"]}
        require(
            owners.isdisjoint(self.consumed)
            and all(owners.isdisjoint(x[1]) for x in self.lock.values())
        )
        require(
            bar in self.stock and bar not in self.lock and slot not in self.calendar
        )
        self.calendar[slot] = bar
        self.lock[bar] = (digest(p), owners, leftover)

    def cancel(self, p, owner, sig):
        Ed25519PublicKey.from_public_bytes(word(owner)).verify(
            sig, encode(["cancel", digest(p)])
        )
        require(p["bar"] in self.lock)
        d, owners, _ = self.lock[p["bar"]]
        require(owner in owners and d == digest(p))
        del self.lock[p["bar"]], self.calendar[p["slot"]]

    def execute(self, p, s, t, failed=False):
        bar = p["bar"]
        require(bar in self.stock and bar in self.lock and self.calendar[t] == bar)
        d, owners, remainder = self.lock[bar]
        require(d == digest(p) and validate(p, s, self.books, t) == remainder)
        self.stock.remove(bar)
        self.consumed.update(owners)
        del self.lock[bar]
        kerf = 2 * len(owners)
        stock = 100 - kerf - remainder
        self.cuts.append(
            dict(
                digest=d,
                slot=t,
                bar=bar,
                parts=stock if not failed else 0,
                rejected=stock if failed else 0,
                kerf=kerf,
                offcut=remainder,
                owner=p["offcut"],
                claims=sorted(owners) if failed else [],
            )
        )
        require(
            sum(self.cuts[-1][k] for k in ("parts", "rejected", "kerf", "offcut"))
            == 100
        )


def experiment():
    keys = [Key.generate() for _ in range(4)]
    books = {
        public(k): Job(public(k), length, i + 2)
        for i, (k, length) in enumerate(zip(keys, [47, 49, 80, 24]))
    }
    jobs = list(books.values())
    pin = secrets.token_hex(32)
    f = Factory(books)

    def approvals(p, owners):
        return {public(k): k.sign(encode(p)).hex() for k in owners}

    rejected = []

    def deny(reason, action):
        try:
            action()
        except (ValueError, InvalidSignature):
            rejected.append(reason)
            return
        raise RuntimeError(reason)

    p = propose(jobs[:2], "B1", 2, pin)
    s = approvals(p, keys[:2])
    deny("missing consent", lambda: f.reserve(p, approvals(p, keys[:1]), 1))
    deny("altered allocation", lambda: f.reserve(dict(p, offcut=jobs[0].owner), s, 1))
    deny("no share", lambda: propose(jobs[2:], "B4", 4, pin))
    f.reserve(p, s, 1)
    deny("duplicate reservation", lambda: f.reserve(p, s, 1))
    cancel = keys[0].sign(encode(["cancel", digest(p)]))
    f.cancel(p, public(keys[0]), cancel)
    books[jobs[0].owner] = Job(jobs[0].owner, 47, 2, version=2)
    deny("withdrawn version", lambda: f.reserve(p, s, 1))
    plan = propose(list(books.values())[:2], "B1", 2, pin)
    sig = approvals(plan, keys[:2])
    f.reserve(plan, sig, 1)
    f.execute(plan, sig, 2)
    deny(
        "rollback irreversible cut",
        lambda: f.cancel(
            plan, public(keys[0]), keys[0].sign(encode(["cancel", digest(plan)]))
        ),
    )
    receipts = [(plan, sig)]
    for i in [2, 3]:
        plan = propose([jobs[i]], "B" + str(i), i + 1, pin)
        sig = approvals(plan, [keys[i]])
        f.reserve(plan, sig, i + 1)
        f.execute(plan, sig, i + 1, i == 2)
        receipts.append((plan, sig))
    require(
        len(f.stock) == 1
        and len(f.consumed) == 4
        and len(f.cuts[1]["claims"]) == 1
        and f.cuts[2]["parts"] == 24
    )
    save(
        Path(os.environ["R"]) / "pooling.json",
        dict(
            kind="digital pilot only",
            completed=3,
            failed=1,
            orders=4,
            receipts=receipts,
            stock=sorted(f.stock),
            cuts=f.cuts,
            rejected=rejected,
            pairedPooledBars=1,
            pairedSeparateBars=2,
            limitations="Same process owns synthetic test keys. No native payment or independently operated client in this pilot.",
        ),
    )


if __name__ == "__main__":
    experiment()
