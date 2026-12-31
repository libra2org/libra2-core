"""One organization. No command accepts an operation, amount, recipient or raw transaction."""

import json
import os
from pathlib import Path
import secrets
import sys
import time

from policy import (
    CLIENTS,
    FIRMS,
    PRIMES,
    ROLES,
    ROUTES,
    SHOPS,
    LIMIT,
    ZERO,
    check,
    normalize,
    serial,
    shortlist,
    tariff,
    use_product,
    witness,
)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "stranger"))
import native19
from channel import load, save

HOME = Path.cwd()


def record(event, **fields):
    with (HOME / "business.ndjson").open("a") as f:
        print(
            json.dumps(dict(event=event, ms=time.time_ns() // 1000000, **fields)),
            file=f,
            flush=True,
        )
        os.fsync(f.fileno())


class Firm:
    offices = {
        "publisher": ["form"],
        "registry": ["permit"],
        "steward": ["permit"],
        "keeper": ["refund", "resolve"],
        "heir": ["rotate"],
    }
    routes = ROUTES
    producers = PRIMES

    def offerable(self, supplier, jobs):
        return supplier["role"] == 3 and not supplier["retired"]

    def __init__(self):
        self.c = load("firm.json")
        self.a = self.c["addresses"]
        self.name = self.c["name"]
        self.id = self.a[self.name]
        self.pin = self.c["pin"]
        self.urls = self.c["apis"]
        self.target = "0x" + self.a["publisher"] + "::lot"
        self.roles = {a: n for n, a in self.a.items()}
        self.paths = {
            self.name: HOME,
            **{k: Path(v) for k, v in self.c["children"].items()},
        }
        self.wallets = {}

    def wallet(self, key):
        os.chdir(self.paths[key])
        if key not in self.wallets:
            if key != self.name:
                check(key.startswith(self.name + "-"))
                allowed = ["grant", "order"]
            elif key in FIRMS:
                allowed = ["join", "grant", "deliver", "consume", "hold"]
            else:
                allowed = self.offices[key]
            native19.OPS["industry"] = allowed
            w = native19.Wallet(
                dict(self.c, type="industry"), self.a["publisher"], self.urls
            )
            check(w.addr == self.a[key])
            self.wallets[key] = w
        return self.wallets[key]

    def send(self, key, op, *args):
        try:
            w = self.wallet(key)
            check(op in w.permit["ops"])
            if op == "order":
                check(
                    120000 <= args[2] <= 450000 and self.a[key.split("-")[1]] == args[1]
                )
            q = dict(pin=self.pin, op=op, args=[self.pin, *args], lost=False)
            save("authorized.json", q)
            h, ok = w.submit(q, False)
            check(ok)
            record("final", function=op, hash=h, key=key)
        finally:
            os.chdir(HOME)

    def admit(self, late=False):
        n = self.name
        if n == "publisher":
            self.send(n, "form", self.a["registry"], self.a["steward"])
        elif n in ("registry", "steward"):
            for firm in ("entrant",) if late else FIRMS[:-1]:
                self.send(n, "permit", self.a[firm])
        elif n == "heir":
            self.send(n, "rotate", self.a["east"])
        else:
            role = ROLES[n]
            cost = (
                (155000 + secrets.randbelow(66000))
                if role == 2
                else (70000 + secrets.randbelow(69000))
            )
            ask, assembly = tariff(role, cost)
            # A cold nominee cannot acquire power until it signs consent.
            self.send(
                n,
                "join",
                self.c["nominee"],
                1_000_000 if role == 1 else 0,
                role,
                ask,
                assembly,
            )
            record(
                "offer",
                role=role,
                cost=cost if role != 1 else 0,
                ask=ask,
                assembly=assembly,
            )

    def grants(self, late=False):
        for name in self.routes[self.name]:
            if (name == "entrant") != late:
                continue
            key = self.name + "-" + name
            args = (self.id, self.a[key], self.a[name], LIMIT, self.c["until"])
            self.send(self.name, "grant", *args)
            self.send(key, "grant", *args)

    def arrival(self):
        if self.name in self.producers:
            self.grants(True)
        else:
            check(self.name in ("registry", "steward", "entrant"))
            self.admit(True)

    def read(self, path):
        for base in self.urls:
            try:
                return native19.get(base, path)
            except OSError:
                pass
        raise OSError("no ledger endpoint")

    def state(self):
        m = normalize(
            self.read(
                "/accounts/0x"
                + self.a["publisher"]
                + "/resource/"
                + self.target
                + "::Market"
            )["data"]
        )
        check(m["pin"] == self.pin)
        return m

    def verify_sale(self, j):
        # A public RPC supplies only a locator. Require a certified consume
        # on the exact paid job and full native state before commissioning.
        def recent():
            end = int(self.read("")["ledger_version"]) + 1
            for _ in range(32):
                start = max(0, end - 100)
                page = self.read(f"/transactions?start={start}&limit={end-start}")
                for row in reversed(page):
                    if (
                        row["type"] == "user_transaction"
                        and native19.short(row["sender"]) == j["root"]
                    ):
                        yield row
                if start == 0:
                    break
                end = start

        for row in recent():
            if (
                not row.get("success")
                or row.get("payload", {}).get("function", "").split("::")[-1]
                != "consume"
            ):
                continue
            h = native19.short(row["hash"])
            (HOME / "proofs").mkdir(exist_ok=True)
            for attempt in range(4):
                try:
                    receipt = native19.readproof(
                        HOME, self.pin, self.c["waypoint"], h, True
                    )
                    break
                except ValueError as exc:
                    if attempt == 3 or "error sending request" not in str(exc):
                        raise
                    time.sleep(1)
            if receipt["args"] != ["20" + self.pin, "20" + j["id"]]:
                continue
            check(
                native19.short(receipt["module"].split("::")[0]) == self.a["publisher"]
                and receipt["module"].endswith("::lot")
                and receipt["payer"] == j["root"]
                and receipt["function"] == "consume"
                and receipt["success"]
            )
            from ledger21 import decode

            actual = decode(receipt["market"])
            check(
                next(q for q in actual["jobs"] if q["id"] == j["id"]) == j
                and j["state"] == 4
                and j["supplier"] == self.id
            )
            record(
                "verified-sale",
                job=j["id"],
                hash=h,
                net=j["price"] - 40000,
                version=receipt["version"],
            )
            return True
        return False

    def buy(self, seller, price, lot, a, b, parent=ZERO):
        worker = self.name + "-" + self.roles[seller]
        key = serial(self.pin, self.a[worker], lot, parent, seller)
        self.send(worker, "order", key, seller, price, a, b, parent, lot)
        return key

    def accept(self, j):
        result = witness(j["stage"], j["a"], j["b"])
        if (j["result"], j["right"]) != result:
            self.send(self.name, "hold", j["id"])
        else:
            self.send(self.name, "consume", j["id"])

    def service(self, market):
        jobs = market["jobs"]
        for j in jobs:
            if j["supplier"] == self.id and j["state"] == 1:
                # Nonzero service time also exposes the loss-of-supplier boundary.
                time.sleep(2 if self.name in SHOPS else 0.3)
                self.send(
                    self.name, "deliver", j["id"], *witness(j["stage"], j["a"], j["b"])
                )
                return True
            if j["root"] == self.id and j["state"] == 2:
                self.accept(j)
                return True
        if self.name not in self.producers:
            return False
        me = next(p for p in market["people"] if p["id"] == self.id)
        for cut in jobs:
            if cut["supplier"] != self.id or cut["stage"] != 1 or cut["state"] != 4:
                continue
            children = [j for j in jobs if j["parent"] == cut["id"]]
            if any(j["state"] != 5 or j["review"] for j in children):
                continue
            if (HOME / ("declined-" + cut["id"])).exists():
                continue
            tried = {j["supplier"] for j in children}
            offers = {
                p["id"]: p["ask"]
                for p in market["people"]
                if self.offerable(p, jobs) and p["id"] not in tried
            }
            cap = min(me["credit"], LIMIT - me["gross"], cut["price"] - 40000)
            selected = shortlist(offers, 205000, cap, history(jobs, self.id))
            record(
                "procurement", parent=cut["id"], quotes=offers, cap=cap, choice=selected
            )
            if selected is None:
                (HOME / ("declined-" + cut["id"])).touch()
                continue
            if not self.verify_sale(cut):
                continue
            self.buy(
                selected, offers[selected], cut["lot"], cut["a"], cut["b"], cut["id"]
            )
            return True
        return False

    def keep(self, market):
        now = int(self.read("")["ledger_timestamp"]) // 1000000
        for j in market["jobs"]:
            if j["state"] == 1 and now > j["expires"]:
                self.send(self.name, "refund", j["id"])
                return
            if j["state"] == 3 or (j["state"] == 2 and now > j["review"] + 8):
                self.send(self.name, "resolve", j["id"])
                return

    def customer(self):
        goal = load("need.json")
        m = self.state()
        me = next(p for p in m["people"] if p["id"] == self.id)
        suppliers = {
            p["id"]: p for p in m["people"] if p["role"] == 2 and not p["retired"]
        }
        quotes = {k: p["ask"] + p["assembly"] for k, p in suppliers.items()}
        budget = min(me["credit"], LIMIT - me["gross"])
        ceiling = min(goal["local"], goal["value"]) - 20000
        selected = shortlist(quotes, ceiling, budget, history(m["jobs"], self.id))
        record(
            "choice",
            need=goal,
            quotes=quotes,
            limit=budget,
            ceiling=ceiling,
            choice=selected,
        )
        if selected is None:
            record(
                "outside",
                action="local" if goal["local"] < goal["value"] else "abstain",
            )
            return
        prime = suppliers[selected]
        lot, a, b = [goal[k] for k in ("lot", "a", "b")]
        cutid = self.buy(selected, prime["ask"], lot, a, b)
        deadline = time.monotonic() + 140
        while time.monotonic() < deadline:
            time.sleep(0.45)
            m = self.state()
            jobs = m["jobs"]
            chain = [j for j in jobs if j["lot"] == lot and j["owner"] == self.id]
            cut = next((j for j in chain if j["id"] == cutid), None)
            if not cut:
                continue
            if cut["state"] == 2:
                self.accept(cut)
                continue
            if cut["state"] == 5:
                break
            done = next((j for j in chain if j["stage"] == 2 and j["state"] == 4), None)
            if not done:
                if cut["state"] == 4 and not any(
                    j["stage"] == 2 and j["state"] < 4 for j in chain
                ):
                    if not any(
                        p["role"] == 3 and p["ask"] <= min(205000, cut["price"] - 40000)
                        for p in m["people"]
                    ):
                        break
                continue
            assembly = next((j for j in chain if j["stage"] == 3), None)
            if not assembly:
                self.buy(selected, prime["assembly"], lot, a, b, done["id"])
                continue
            if assembly["state"] == 2:
                self.accept(assembly)
                continue
            if assembly["state"] == 4:
                record("used", **use_product(cut, done, assembly))
                return
            if assembly["state"] == 5:
                break
        record("incomplete", job=cutid)

    def operate(self):
        if self.name in CLIENTS:
            self.customer()
            return
        end = time.monotonic() + 220
        while time.monotonic() < end and not Path("pause").exists():
            m = self.state()
            if self.name == "keeper":
                self.keep(m)
            else:
                self.service(m)
            time.sleep(0.45)


def history(jobs, root):
    out = {}
    for j in jobs:
        if j["root"] == root and j["state"] >= 4:
            row = out.setdefault(j["supplier"], [0, 0])
            row[j["state"] - 4] += 1
    return out


if __name__ == "__main__":
    actor = Firm()
    {
        "admit": actor.admit,
        "arrival": actor.arrival,
        "grants": actor.grants,
        "operate": actor.operate,
    }[sys.argv[1]]()
