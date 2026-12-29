"""Signed service advertisements. Directories and cursors are never spend credentials."""

import json
import sqlite3
import tempfile
from pathlib import Path

import federation as f
from conformance import denied, service


class Reader:
    def __init__(self, folder):
        self.folder = folder
        self.trust, _ = f.config(folder)
        self.db = sqlite3.connect(folder / "subscriber.sqlite")
        self.db.executescript(
            "CREATE TABLE IF NOT EXISTS events(id PRIMARY KEY,packet); CREATE TABLE IF NOT EXISTS position(peer PRIMARY KEY,n);"
        )

    def pull(self, name, port):
        cursor = self.db.execute(
            "SELECT n FROM position WHERE peer=?", (name,)
        ).fetchone()
        start = cursor[0] if cursor else 0
        page = f.call(self.folder, port, name, "events.read", dict(after=start))
        f.require(
            start + len(page["facts"]) == page["cursor"] and len(page["facts"]) <= 8
        )
        with self.db:
            for event in page["facts"]:
                f.verify(event, self.trust["peers"][event["body"]["actor"]]["key"])
                self.db.execute(
                    "INSERT OR IGNORE INTO events VALUES(?,?)",
                    (f.digest(event), f.encode(event)),
                )
            self.db.execute(
                "INSERT OR REPLACE INTO position VALUES(?,?)", (name, page["cursor"])
            )
        return page["cursor"]

    def offers(self):
        groups = {}
        for (packet,) in self.db.execute("SELECT packet FROM events"):
            v = f.decode(packet)["body"]
            if v["kind"] not in ("offer", "revocation"):
                continue
            key = (v["actor"], v["conversation"])
            groups.setdefault(key, []).append(packet)
        out = []
        for packets in groups.values():
            latest = max(f.decode(x)["body"]["revision"] for x in packets)
            top = [x for x in packets if f.decode(x)["body"]["revision"] == latest]
            f.require(len(top) == 1, "equivocation")
            item = f.fact(f.decode(top[0]), self.trust)
            if item["kind"] == "offer":
                out.append(item)
        return out


def test():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder) / "lab"
        f.issue(root, ["east", "west", "buyer", "provider"])
        buyer = root / "buyer"
        p = root / "provider"

        def offer(n, price, ttl=60):
            return f.publish(
                p,
                "offer",
                "0" * 64,
                n,
                dict(
                    service="layout",
                    capabilities=["optimize"],
                    profiles=[f.VERSION],
                    operations=["service.quote"],
                    quality="2 sheets",
                    price=price,
                    available=1,
                    settlement="native",
                    assurance="A0",
                    revocations="0" * 64,
                ),
                ttl,
            )

        def send(peer, port, fact):
            return f.call(p, port, peer, "facts.append", dict(fact=fact))

        with service(root / "west") as w:
            with service(root / "east") as e:
                record = offer(1, 90)
                send("east", e, record)
                send("west", w, record)
                denied(lambda: send("west", w, offer(2, 10, -5)))
                denied(lambda: send("east", e, offer(1, 100)))
                r = Reader(buyer)
                r.pull("east", e)
                r.pull("west", w)
                f.require(len(r.offers()) == 1)
                send("east", e, offer(2, 40))
                r.pull("east", e)
                r.db.close()
            r = Reader(buyer)
            send("west", w, offer(2, 50))
            r.pull("west", w)
            denied(r.offers)
            send("west", w, offer(3, 60))
            f.require(r.pull("west", w) == 3)
            f.require(r.offers()[0]["payload"]["price"] == 60)
            send("west", w, f.publish(p, "revocation", "0" * 64, 4, {}))
            r.pull("west", w)
            f.require(not r.offers())
            r.db.close()
        with service(root / "west") as w:
            r = Reader(buyer)
            f.require(r.pull("west", w) == 4 and not r.offers())
            r.db.close()
        return dict(directories=2, cursor=4, conflict="rejected", withdrawn=1)


if __name__ == "__main__":
    print(json.dumps(test()))
