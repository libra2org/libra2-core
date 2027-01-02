"""One organization. No command accepts an operation, amount, recipient or raw transaction."""

import json
import os
from pathlib import Path
import secrets
import sys
import time

from roles import (
    KEEPERS,
    schedule,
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
                allowed = ["grant", "order", "backed"]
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
            if op in ("order", "backed"):
                check(
                    120000 <= args[2] <= 450000 and self.a[key.split("-")[1]] == args[1]
                )
            if op == "backed":
                fee, lot = divmod(args[6], 6)
                check(
                    0 < fee <= 200000
                    and args[2] + fee <= LIMIT
                    and args[5] in [ZERO, *[self.a[x] for x in KEEPERS]]
                )
                record(
                    "exposure",
                    job=args[0],
                    price=args[2],
                    ceiling=fee,
                    total=fee + args[2],
                    lot=lot,
                    preferred=args[5],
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
            cost = self.c["basis"]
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
            if self.name != "entrant" and (name == "entrant") != late:
                continue
            key = self.name + "-" + name
            args = (self.id, self.a[key], self.a[name], LIMIT, self.c["until"])
            self.send(self.name, "grant", *args)
            self.send(key, "grant", *args)

    def arrival(self):
        if self.name in CLIENTS or self.name == "entrant":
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
            for _ in range(200):
                start = max(0, end - 16)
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
                    # A lagging seat may not hold a transaction another seat already listed.
                    if attempt == 3 or not any(w in str(exc) for w in ("error sending request", "TransactionNotFound")):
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
            from ledger22 import decode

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
        if parent == ZERO and self.cover[1]:
            who, fee, _ = self.cover
            self.send(worker, "backed", key, seller, price, a, b, who, 6 * fee + lot)
        else:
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
                time.sleep(2 if self.name in SHOPS or self.c["kind"] == "gone" else 0.3)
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

    def bid(self):
        check(self.name in KEEPERS)
        price = self.c["basis"] * 6 // 5
        record("quote", price=price, basis=self.c["basis"])
        self.send(self.name, "bid", price, self.c["until"])

    def draw(self):
        row = next(b for b in self.state()["bids"] if b["keeper"] == self.id)
        if row["earned"] > row["drawn"]:
            self.send(self.name, "collect")

    def evidence(self, j, c):
        end = int(self.read("")["ledger_version"]) + 1
        for _ in range(200):
            start = max(0, end - 16)
            for row in reversed(
                self.read(f"/transactions?start={start}&limit={end-start}")
            ):
                payload = row.get("payload", {})
                if not row.get("success") or payload.get("function", "").split("::")[
                    -1
                ] not in ("backed", "order", "deliver", "hold"):
                    continue
                args = payload.get("arguments", [])
                if len(args) < 2 or native19.short(args[1]) != j["id"]:
                    continue
                h = native19.short(row["hash"])
                (HOME / "proofs").mkdir(exist_ok=True)
                receipt = native19.readproof(
                    HOME, self.pin, self.c["waypoint"], h, True
                )
                check(
                    receipt["success"]
                    and receipt["args"][:2] == ["20" + self.pin, "20" + j["id"]]
                    and native19.short(receipt["module"].split("::")[0])
                    == self.a["publisher"]
                )
                m = decode(receipt["market"])
                check(
                    m["pin"] == self.pin
                    and (j, c) in zip(m["jobs"], m["covers"], strict=True)
                )
                record("claim-proof", job=j["id"], hash=h, version=receipt["version"])
                return
            end = start
            if not end:
                break
        raise ValueError("no matching claim evidence")

    def keep(self, market):
        now = int(self.read("")["ledger_timestamp"]) // 1000000
        for j, c in zip(market["jobs"], market["covers"], strict=True):
            if j["state"] >= 4:
                continue
            due = j["expires"] + 1 if j["state"] == 1 else j["review"]
            if now < due and j["state"] != 3:
                continue
            if c["preferred"] not in (ZERO, self.id) and now < due + 12:
                continue
            if c["preferred"] == ZERO and self.name == "relief" and now < due + 12:
                continue
            price = c["ceiling"]
            willing = price >= self.c["basis"]
            if self.c["kind"] == "silent" and now < due + (
                24 if c["preferred"] == self.id else 36
            ):
                willing = False
            # Disclosed gas subsidy for uncovered intermediate procurement.
            duty = j["stage"] > 1 and self.name == "keeper"
            rec = HOME / ("decision-" + j["id"] + "-" + str(willing))
            if not rec.exists():
                record(
                    "decision",
                    job=j["id"],
                    due=due,
                    now=now,
                    price=price,
                    cost=self.c["basis"],
                    willing=willing,
                    duty=duty,
                )
                rec.touch()
            if not (willing or duty):
                continue
            self.evidence(j, c)
            self.send(self.name, "refund" if j["state"] == 1 else "resolve", j["id"])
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
        self.cover = schedule(
            self.c["kind"], m, goal, budget, quotes.get(selected, LIMIT)
        )
        record(
            "choice",
            coverage=self.cover,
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
            if cut["state"] == 2 and self.c["kind"] in (
                "last",
                "fallback",
                "silent",
                "fixed",
                "unpaid",
                "split",
            ):
                time.sleep(3)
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
            if self.name in KEEPERS:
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


from roles import BACKUPS, NOMINEES, interruption
from ledger22 import decode


class Participant(Firm):
    routes = ROUTES
    producers = PRIMES + BACKUPS
    offices = dict(
        Firm.offices,
        **{n: ["bid", "refund", "resolve", "collect"] for n in KEEPERS},
        steward=["permit", "rotate"],
        **{n: ["rotate", "grant", "deliver", "consume", "hold"] for n in BACKUPS},
    )

    def __init__(self):
        super().__init__()
        if self.name in BACKUPS:
            self.principal = next(n for n, h in NOMINEES.items() if h == self.name)
            self.id = self.a[self.principal]
        self.checked = set()

    def admit(self, late=False):
        if self.name in BACKUPS:
            check(not late)
            self.send(self.name, "rotate", self.id)
        else:
            super().admit(late)

    def certify(self, job):
        # State from REST is only a hint. Require a final timeout on the
        # nominated principal's exact generation-one invoice.
        if job["id"] in self.checked:
            return
        end = int(self.read("")["ledger_version"]) + 1
        for _ in range(200):
            start = max(0, end - 16)
            page = self.read(f"/transactions?start={start}&limit={end-start}")
            for row in reversed(page):
                if not (
                    row.get("success")
                    and row.get("payload", {})
                    .get("function", "")
                    .endswith("::lot::refund")
                ):
                    continue
                h = native19.short(row["hash"])
                (HOME / "proofs").mkdir(exist_ok=True)
                receipt = native19.readproof(
                    HOME, self.pin, self.c["waypoint"], h, True
                )
                if receipt["args"] != ["20" + self.pin, "20" + job["id"]]:
                    continue
                check(
                    receipt["success"]
                    and receipt["function"] == "refund"
                    and native19.short(receipt["module"].split("::")[0])
                    == self.a["publisher"]
                    and receipt["module"].endswith("::lot")
                )
                state = decode(receipt["market"])
                check(job in state["jobs"] and state["pin"] == self.pin)
                record(
                    "timeout-proof", job=job["id"], hash=h, version=receipt["version"]
                )
                self.checked.add(job["id"])
                return
            end = start
            if not end:
                break
        raise ValueError("no certified timeout")

    def succession(self, m):
        for prime, backup in NOMINEES.items():
            if self.name not in ("steward", backup):
                continue
            if not any(p["id"] == self.a[prime] for p in m["people"]):
                continue
            p = next(p for p in m["people"] if p["id"] == self.a[prime])
            check(p["confirmed"] and p["successor"] == self.a[backup])
            if p["generation"] == 2:
                if self.name == backup:
                    check(p["controller"] == self.a[self.name])
                    return self.serve_as_successor(m)
                continue
            job = interruption(m, p["id"])
            if job and p["recovering"] == (self.name == "steward"):
                self.certify(job)
                self.send(self.name, "rotate", p["id"])
                return True
        return False

    def serve_as_successor(self, m):
        # New workers consent in their own wallets. Old grants are never
        # re-used. Reconstruct even a partially completed handshake.
        for seller in self.routes[self.name]:
            if not any(p["id"] == self.a[seller] and p["joined"] for p in m["people"]):
                continue
            key = self.name + "-" + seller
            g = next((g for g in m["grants"] if g["agent"] == self.a[key]), None)
            args = (self.id, self.a[key], self.a[seller], LIMIT, self.c["until"])
            if not g:
                self.send(self.name, "grant", *args)
                return True
            check(
                g["root"] == self.id
                and g["supplier"] == self.a[seller]
                and g["generation"] == 2
                and not g["revoked"]
            )
            if not g["accepted"]:
                self.send(key, "grant", *args)
                return True
        return super().service(m)

    def offerable(self, supplier, jobs):
        return super().offerable(supplier, jobs) and not any(
            j["supplier"] == supplier["id"] and j["state"] == 5 and not j["review"]
            for j in jobs
        )

    def service(self, m):
        if self.name in (*BACKUPS, "steward"):
            return self.succession(m)
        return super().service(m)


if __name__ == "__main__":
    check(
        sys.argv[1:]
        in ([x] for x in ("bid", "admit", "operate", "arrival", "grants", "draw"))
    )
    getattr(Participant(), sys.argv[1])()
