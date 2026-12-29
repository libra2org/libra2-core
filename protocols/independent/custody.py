"""AgentWallet procurement sidecar. Admission can only restrict a native mandate."""

import sqlite3
import time
from contextlib import closing
from pathlib import Path

from federation import (
    Ed25519PrivateKey,
    decode,
    digest,
    encode,
    public,
    require,
    sign,
    verify,
)

ASSET = "0x1::libra2_coin::Libra2Coin"
ACTIONS = [
    "computation",
    "information",
    "manufacturing",
    "sell",
    "verify",
    "sponsor",
    "reserve",
]


def mandate(key, domain, principal, generation, limit):
    require(type(limit) == int and 0 < limit < 2**53)
    return dict(
        domain=domain,
        principal=principal,
        generation=generation,
        asset=ASSET,
        recipient=public(key),
        actions=ACTIONS,
        amount=limit,
        budget=limit,
        expires=int(time.time()) + 3600,
    )


def narrow(parent, child):
    require(
        set(child) == set(parent)
        and all(
            child[k] == parent[k]
            for k in ("domain", "principal", "generation", "asset")
        )
    )
    require(
        type(child["actions"]) == list
        and 0 < len(child["actions"]) <= len(parent["actions"])
        and set(child["actions"]) <= set(parent["actions"])
    )
    require(
        all(
            type(child[k]) == int and 0 < child[k] <= parent[k]
            for k in ("expires", "budget", "amount")
        )
    )
    require(
        child["amount"] <= child["budget"]
        and len(bytes.fromhex(child["recipient"])) == 32
    )


class Book:
    """One authoritative durable journal per principal, never a per-delegate copy."""

    def __init__(self, path, root):
        self.path = Path(path)
        self.root = root
        narrow(root, root)
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS authority(id INTEGER PRIMARY KEY,root);
            CREATE TABLE IF NOT EXISTS holds(id PRIMARY KEY,packet,amount INTEGER,state);
            CREATE TABLE IF NOT EXISTS path(id,cap,PRIMARY KEY(id,cap));
            CREATE TABLE IF NOT EXISTS revoked(cap PRIMARY KEY);
            """)
            db.execute("INSERT OR IGNORE INTO authority VALUES(1,?)", (encode(root),))
            self.current(db)

    def current(self, db):
        require(
            db.execute("SELECT root FROM authority").fetchone()[0] == encode(self.root),
            "stale owner",
        )

    def admin(self, packet):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.current(db)
            b = verify(packet, self.root["recipient"])
            require(b["authority"] == digest(self.root))
            if b["op"] == "revoke":
                db.execute("INSERT OR IGNORE INTO revoked VALUES(?)", (b["cap"],))
            elif b["op"] == "succeed":
                successor = dict(
                    self.root,
                    recipient=b["key"],
                    generation=self.root["generation"] + 1,
                )
                narrow(successor, successor)
                db.execute("UPDATE authority SET root=?", (encode(successor),))
                return successor
            else:
                raise ValueError("authority")

    def hold(self, chain, request):
        require(len(chain) <= 3)
        caps = [self.root]
        for grant in chain:
            g = verify(grant, caps[-1]["recipient"])
            require(set(g) == {"grant", "parent"} and g["parent"] == digest(caps[-1]))
            narrow(caps[-1], g["grant"])
            caps.append(g["grant"])
        b = verify(request, caps[-1]["recipient"])
        require(
            set(b) == set("cap id amount action terms".split())
            and b["cap"] == digest(caps[-1])
        )
        require(
            type(b["amount"]) == int
            and 0 < b["amount"] <= caps[-1]["amount"]
            and b["action"] in caps[-1]["actions"]
        )
        require(
            all(
                len(b[k]) == 64 and bytes.fromhex(b[k]).hex() == b[k]
                for k in ["id", "terms"]
            )
        )
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.current(db)
            require(time.time() < caps[-1]["expires"])
            require(
                not db.execute("SELECT 1 FROM holds WHERE id=?", (b["id"],)).fetchone(),
                "occupied",
            )
            for i, cap in reversed(list(enumerate(caps))):
                tag = digest(cap)
                require(
                    not db.execute(
                        "SELECT 1 FROM revoked WHERE cap=?", (tag,)
                    ).fetchone()
                )
                used = db.execute(
                    "SELECT coalesce(sum(amount),0) FROM holds"
                    + (" JOIN path USING(id) WHERE cap=?" if i else ""),
                    (tag,) if i else (),
                ).fetchone()[0]
                require(used + b["amount"] <= cap["budget"], "exposure")
                db.execute("INSERT INTO path VALUES(?,?)", (b["id"], tag))
            db.execute(
                "INSERT INTO holds VALUES(?,?,?,?)",
                (b["id"], encode([chain, request]), b["amount"], "UNCERTAIN"),
            )
        return b["id"]

    def export(self):
        with closing(sqlite3.connect(self.path)) as db:
            self.current(db)
            rows = db.execute(
                "SELECT id,amount,state,packet FROM holds ORDER BY id"
            ).fetchall()
            return dict(
                spendable=self.root["budget"] - sum(row[1] for row in rows),
                holds=[
                    dict(id=i, amount=a, state=s, commitment=digest(decode(p)))
                    for i, a, s, p in rows
                ],
            )


def drill(root):
    import concurrent.futures as cf

    from conformance import denied

    owner, a, b, heir = [Ed25519PrivateKey.generate() for _ in range(4)]
    parent = mandate(owner, "lab", "buyer", 1, 100)
    path = root / "holds.sqlite"
    book = Book(path, parent)

    def delegate(k):
        cap = dict(
            parent, amount=10, actions=["information"], recipient=public(k), budget=70
        )
        return sign(owner, dict(grant=cap, parent=digest(parent)))

    def submit(i, k):
        g = delegate(k)
        req = sign(
            k,
            dict(
                id=digest(i),
                terms=digest([i, 9]),
                amount=10,
                cap=digest(g["body"]["grant"]),
                action="information",
            ),
        )
        try:
            return book.hold([g], req)
        except ValueError as e:
            require(str(e) == "exposure")
            return None

    with cf.ThreadPoolExecutor(8) as workers:
        done = list(workers.map(lambda i: submit(i, [a, b][i % 2]), range(32)))
    require(sum(bool(x) for x in done) == 10)
    for change in [
        dict(asset="other"),
        dict(domain="another"),
        dict(actions=["vote"]),
        dict(budget=101),
        dict(generation=2),
    ]:
        denied(lambda: narrow(parent, dict(parent, **change)))
    denied(
        lambda: book.admin(
            sign(a, dict(op="succeed", authority=digest(parent), key=public(a)))
        )
    )
    cap = digest(delegate(a)["body"]["grant"])
    book.admin(sign(owner, dict(op="revoke", cap=cap, authority=digest(parent))))
    denied(lambda: submit(35, a))
    successor = book.admin(
        sign(owner, dict(op="succeed", authority=digest(parent), key=public(heir)))
    )
    denied(book.export)
    recovered = Book(path, successor).export()
    require(recovered["spendable"] == 0 and len(recovered["holds"]) == 10)
    return dict(
        attempts=32, authorized=10, held=100, remaining=0, successor_generation=2
    )


if __name__ == "__main__":
    import json
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as d:
        print(json.dumps(drill(Path(d))))
