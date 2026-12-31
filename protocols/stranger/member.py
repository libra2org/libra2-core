"""An autonomous workshop member. No input from the supervisor after introduction."""

import hashlib
import os
import secrets
import sys
import random
import threading
import time
from pathlib import Path
from channel import (
    Channel,
    digest,
    encode,
    load,
    port,
    public,
    save,
    uint,
    word,
    require,
)
from common19 import evaluate
from native19 import Wallet, note, short


def result(a, b):
    return 1 if a + b + 2 <= 100 else 2


class Member:
    def __init__(self, c):
        self.c = c
        self.pin = c["pin"]
        self.registry = [c["issuer"], c["url"], c["cert"]]
        self.ch = Channel(self.pin, self.dispatch)
        self.peers = {}
        if Path("peers.json").exists():
            self.peers = load("peers.json")
        if not Path("domain.json").exists():
            pub, rest, backup, charter, nonce = self.ch.call(self.registry, "discover")
            require(
                charter == c["charter"]
                and pub == c["publisher"]
                and [rest, backup] == c["apis"]
            )
            self.w = Wallet(c, pub, [rest, backup])
            payload = [
                c["invite"],
                nonce,
                self.w.pk,
                self.ch.url,
                self.ch.cert,
                c["role"],
            ]
            from channel import keyfile

            body = [
                "register",
                self.pin,
                charter,
                c["invite"],
                nonce,
                self.ch.key,
                *payload[2:],
            ]
            sig = keyfile("secret").sign(encode(body)).hex()
            hashes = self.ch.call(self.registry, "enroll", *payload, sig)
            require(len(hashes) == 1)
            save("domain.json", [pub, rest, backup])
        else:
            pub, rest, backup = load("domain.json")
            self.w = Wallet(c, pub, [rest, backup])
        self.me = self.w.addr
        self.ch.start()
        if self.me not in self.active(self.w.state()):
            self.w.action("join", self.ch.key)
        save(
            "public.json",
            dict(address=self.me, key=self.ch.key, url=self.ch.url, cert=self.ch.cert),
        )
        note("member", address=self.me, role=c["role"], runtime=c["language"])
        self.refresh()

    def active(self, m):
        return {short(x["who"]): x for x in m["members"] if x["active"]}

    def refresh(self):
        row = self.ch.call(self.registry, "members")
        require(len(row) % 5 == 0)
        view = self.active(self.w.state())
        peers = {}
        for i in range(0, len(row), 5):
            addr, key, url, cert, role = row[i : i + 5]
            port(url)
            word(key)
            word(cert)
            word(addr)
            if addr not in view:
                continue
            require(
                short(view[addr]["key"]) == key
                and int(view[addr]["role"]) == uint(role)
            )
            peers[addr] = [key, url, cert, role]
        self.peers = peers
        save("peers.json", peers)

    def terms(self, j, buyer, seller, service, a, b, price):
        return evaluate(
            self.c["language"],
            ["offer", self.pin, j, buyer, seller, *map(str, (service, a, b, price))],
        )["terms"]

    def dispatch(self, pk, method, args):
        require(method == "quote", "UNSUPPORTED")
        require(self.c["role"] != "1")
        j, service, a, b = args
        word(j)
        a = uint(a)
        b = uint(b)
        service = uint(service)
        require(service in (1, 2) and 10 <= a <= 89 and 10 <= b <= 89)
        m = self.w.state()
        users = self.active(m)
        buyer = next(
            (
                n
                for n, x in users.items()
                if short(x["key"]) == pk and int(x["role"]) != 2
            ),
            None,
        )
        require(buyer and buyer != self.me and self.me in users)
        path = Path("offer-" + j + ".json")
        if path.exists():
            offer = load(path)
            require(offer[:4] == [buyer, service, a, b], "CONFLICT")
            return [str(offer[4]), offer[5]]
        busy = sum(
            short(x["seller"]) == self.me and int(x["state"]) not in (3, 4)
            for x in m["jobs"]
        )
        require(busy < 3, "BUSY")
        sold = sum(
            short(x["seller"]) == self.me and int(x["state"]) == 3 for x in m["jobs"]
        )
        floor = self.c["cost"] + busy * 38000 + service * 9000
        price = max(120000, floor + secrets.randbelow(85000) + min(sold, 5) * 2400)
        require(price <= self.c["limit"])
        h = self.terms(j, buyer, self.me, service, a, b, price)
        save(path, [buyer, service, a, b, price, h])
        note("quoted", job=j, buyer=buyer, price=price, cost=floor)
        return [str(price), h]

    def process(self, m):
        for x in m["jobs"]:
            j = short(x["id"])
            state = int(x["state"])
            h = short(x["terms"])
            a, b = int(x["a"]), int(x["b"])
            code = result(a, b)
            if state == 1 and short(x["seller"]) == self.me:
                offer = Path("offer-" + j + ".json")
                if not offer.exists():
                    continue
                require(
                    load(offer)
                    == [short(x["payer"]), int(x["service"]), a, b, int(x["price"]), h]
                )
                self.w.action("deliver", j, h, code)
                return True
            if short(x["payer"]) != self.me:
                continue
            if state == 1 and int(self.w.read()["ledger_timestamp"]) // 1000000 > int(
                x["expires"]
            ):
                self.w.action("refund", j)
                return True
            if state != 2:
                continue
            require(
                load("buy-" + j + ".json")
                == [j, short(x["seller"]), h, int(x["service"]), a, b, int(x["price"])]
            )
            require(code == int(x["code"]))
            path = Path("used-" + j + ".json")
            if not path.exists():
                consumed = int(x["service"]) == 1
                artifact = dict(
                    receipt=[j, h, code],
                    bars=code if consumed else 0,
                    parts=[a, b],
                    service=int(x["service"]),
                    kerf=2 if consumed else 0,
                    remnant=100 * code - a - b - 2 if consumed else 0,
                )
                save(path, artifact)
                note("used", job=j, **artifact)
            tx, _ = self.w.action("consume", j, h, code, lost=bool(self.c.get("drill")))
            if destination := os.getenv("ALINK_RECEIPT_DIR"):
                # The locator is untrusted. Validate the BCS proof against
                # locally retained terms and the pinned deployment at the reader.
                path = Path(destination) / (word(j).hex() + ".bcs")
                blob = (Path("proofs") / (tx + ".bcs")).read_bytes()
                require(0 < len(blob) <= 4 << 20)
                temp = path.with_suffix(".tmp")
                with temp.open("xb") as f:
                    f.write(word(tx) + blob)
                    f.flush()
                    os.fsync(f.fileno())
                temp.replace(path)
            return True
        return False

    def choose(self, budget, n):
        j = secrets.token_hex(32)
        a, b = 10 + secrets.randbelow(80), 10 + secrets.randbelow(80)
        service = 2 if self.c["role"] == "3" else 1
        outside = 220000 + secrets.randbelow(300000)
        if self.c["shocks"]:
            if 4 <= n < 7:
                outside //= 4
            if 8 <= n < 11:
                outside += 150000
        limit = min(budget, self.c["limit"], outside - 30000)
        target = None
        if self.c.get("pairings"):
            # Conformance only. All three independently discovered seller
            # addresses must be exercised once per SDK, regardless of price rank.
            suppliers = sorted(a for a, row in self.peers.items() if row[3] == "2")
            require(len(suppliers) == 3 and 0 <= n < 3)
            target = suppliers[n]
            limit = min(budget, self.c["limit"])
        bids = []
        for seller, values in list(self.peers.items()):
            if seller == self.me or values[3] == "1" or (target and seller != target):
                continue
            try:
                price, h = self.ch.call(
                    values[:3], "quote", j, str(service), str(a), str(b)
                )
                price = uint(price)
                require(
                    120000 <= price <= 650000
                    and h == self.terms(j, self.me, seller, service, a, b, price)
                )
                bids.append([price, seller, h])
            except (OSError, ValueError) as e:
                note("decline", job=j, peer=seller, reason=str(e)[:80])
        eligible = [x for x in bids if x[0] <= limit]
        note(
            "decision",
            job=j,
            bids=bids,
            budget=budget,
            limit=limit,
            service=service,
            n=n,
            a=a,
            b=b,
            eligible=len(eligible),
        )
        if not eligible:
            return
        price, seller, h = min(eligible, key=lambda x: (x[0], digest([j, x[1]])))
        order = [j, seller, h, service, a, b, price]
        save("buy-" + j + ".json", order)
        self.w.action("order", *order)

    def run(self):
        nxt = 0
        stage = Path("opportunity.json")
        n = load(stage) if stage.exists() else 0
        while True:
            try:
                if time.monotonic() >= nxt:
                    nxt = time.monotonic() + 6
                    try:
                        self.refresh()
                    except (ValueError, OSError):
                        require(self.peers)
                m = self.w.state()
                if self.process(m):
                    continue
                me = self.active(m).get(self.me)
                if not me:
                    return
                credit = int(me["credit"])
                live = sum(
                    short(x["payer"]) == self.me and int(x["state"]) not in (3, 4)
                    for x in m["jobs"]
                )
                if (
                    self.c["role"] != "2"
                    and n < self.c["horizon"]
                    and live == 0
                    and credit >= 120000
                    and len(
                        [
                            s
                            for s, v in self.peers.items()
                            if v[3] != "1" and s != self.me
                        ]
                    )
                    >= (3 if self.c.get("pairings") else 2)
                ):
                    save(stage, n + 1)
                    self.choose(credit, n)
                    n += 1
                elif self.c["role"] == "1" and n >= self.c["horizon"] and not live:
                    save("complete.json", dict(n=n))
                time.sleep(0.45)
            except OSError:
                if Path("pending.json").exists():
                    raise
                time.sleep(0.5)


if __name__ == "__main__":
    Member(load("local.json")).run()
