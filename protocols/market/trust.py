"""Binding, randomized, separate deployment for the settlement-choice experiment."""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from campaign import Trial, audit as chain_audit
from common import *
from audit18 import trace, h
from replica import Service
import random

R = Path(os.environ["R"])


class Choice(Trial):
    program = "choice.mjs"

    def launch(self, n):
        path = self.d / ("person-" + n) / "operator.json"
        save(path, dict(load(path), panel=self.panel))
        super().launch(n)

    def run(self):
        self.actors = {}
        rng = random.SystemRandom()
        ids = [p * 9 + i for p in range(6) for i in range(3 if p else 9)]
        self.panel = {}
        for j in range(4):
            prices = [-20000, 0, 10000, 30000, 60000, 120000]
            rng.shuffle(prices)
            for i, price in zip(ids[j * 6 : j * 6 + 6], prices):
                self.panel[i] = dict(
                    minimum=min(j, 2), premium=price, cap=400000 if j != 3 else 350000
                )
        save(R / "schedule.json", self.panel)
        try:
            self.prepare(0)
            self.watch(lambda m: int(m["period"]) == 6)
            time.sleep(3)
            for n in list(self.actors):
                self.stop(n)
            records = self.snapshot()
            save(self.out / "balances.json", {k: self.balance(k) for k in self.addr})
        finally:
            for n in list(self.actors):
                self.stop(n)
            self.close()
        self.consensus_trace()
        chain_audit(self.out, records)
        (R / "deployment").write_text(self.name)


def compare():
    d = R / (R / "deployment").read_text()
    c = load(d / "config.json")
    events, _, _ = trace(d, c)
    panel = load(R / "schedule.json")
    selections = []
    for x in events:
        if x["type"] != "selection":
            continue
        r = x["data"]
        p = r["policy"]
        t = r["t"]
        require(p == panel[str(r["i"])] and len(r["offered"]) == 5)
        book = [
            a
            for a in r["offered"]
            if a["tier"] >= p["minimum"] and a["price"] <= p["cap"]
        ]
        require(t == min(book, key=lambda a: a["price"], default=None))
        if t:
            require(
                any(
                    e["type"] == "answered"
                    and e["data"]["out"]["b"]["data"] == t
                    and e["who"] == x["who"]
                    for e in events
                )
            )
        selections.append(dict(r, buyer=x["who"]))
    require(len(selections) == len(panel) == len(set(x["i"] for x in selections)) == 24)
    native = {x["i"]: x["t"] for x in selections if x["t"] and x["t"]["tier"] >= 3}
    paid = []
    gas = 0
    group = []
    accounts = {v[2:]: k for k, v in c["addresses"].items()}
    money = {n: 0 for n in c["addresses"]}
    money["seed"] = 100000000000
    for u in load(d / "verified-users.json"):
        v = proof(d, c, u["hash"])
        require(v["success"])
        who = accounts[v["payer"]]
        op = v["function"]
        args = v["args"]
        money[who] -= v["gas"]
        gas += v["gas"]
        if op == "transfer":
            value = int.from_bytes(bytes.fromhex(args[1]), "little")
            money[who] -= value
            money[accounts[args[0]]] += value
        elif op == "form":
            money[who] -= 4240000
        elif op == "order":
            i = int.from_bytes(bytes.fromhex(args[0]), "little")
            require(v["state"]["items"][i % 9]["terms"] == h(native[i]))
            money[who] -= native[i]["price"]
        elif op == "settle":
            p, mask = [int.from_bytes(bytes.fromhex(q), "little") for q in args]
            group.append(mask.bit_count())
            for j in range(9):
                if mask & (1 << j):
                    i = p * 9 + j
                    t = native[i]
                    r = v["state"]["items"][j]
                    require(
                        r["state"] == 10
                        and r["terms"] == h(t)
                        and t["price"] == r["price"]
                        and i not in paid
                    )
                    require(mask.bit_count() == 1 or t["route"] == "aggregate")
                    paid.append(i)
                    for n, value in [
                        (r["seller"], t["price"] - 105000),
                        (8, 30000),
                        (9, 20000),
                        (10, 15000),
                        (11, 15000),
                    ]:
                        money[ROLES[n]] += value
    require(sorted(paid) == sorted(native) and money == load(d / "balances.json"))
    alternatives = {}
    for k, n in enumerate([0, 1, 3]):
        x = Service(R / ("route-" + str(k)), n)
        try:
            for q in selections:
                if not q["t"] or q["t"]["tier"] != k:
                    continue
                i = q["i"]
                for role, op in [
                    ("customer", "reserve"),
                    ("mill", "book"),
                    ("mill", "ready"),
                    ("customer", "exercise"),
                    ("mill", "deliver"),
                    ("review", "check"),
                    ("customer", "consume"),
                    ("relay", "settle"),
                ]:
                    x.call(role, op, i, price=q["t"]["price"], fee=0)
            alternatives[k] = x.audit()
        finally:
            x.stop()
    premiums = [native[i]["price"] - 360000 for i in paid]
    out = dict(
        choices=selections,
        paid=paid,
        releaseSizes=group,
        premiums=premiums,
        highest=max(premiums, default=None),
        alternatives=alternatives,
        gas=gas,
        balances=money,
        pin=c["pin"],
    )
    save(R.parent / "trust.json", out)
    print(paid, premiums, group)


if __name__ == "__main__":
    if not (R / "deployment").exists():
        Choice().run()
    compare()
