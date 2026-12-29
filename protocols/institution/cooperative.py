"""Native founder-loss experiment. The driver controls faults and transports."""

from native import *
from link import Link, TOOLS, ZERO
from replay import audit
import itertools, threading, select


class Company(Lab):
    def call(self, role, **data):
        if role not in self.children:
            d = self.d / ("service-" + role)
            d.mkdir(exist_ok=True)
            rule = d / "policy.sb"
            rule.write_text(
                (L / "offline.sb").read_text()
                + f'\n(deny file-read-data file-write* (subpath "{V}/private"))\n(allow file-read-data file-write* (subpath "{d}"))\n'
            )
            self.children[role] = sp.Popen(
                sandbox(rule, sys.executable, "-B", HERE / "workshop.py", role),
                stdin=sp.PIPE,
                stdout=sp.PIPE,
                env={"PATH": "/usr/bin:/bin"},
                cwd=d,
                start_new_session=True,
            )
            self.log("started", process=role)
        proc = self.children[role]
        proc.stdin.write(json.dumps(data).encode() + b"\n")
        proc.stdin.flush()
        need(select.select([proc.stdout], [], [], 10)[0], role)
        return json.loads(proc.stdout.readline(8192))

    def motion(self, kind, value=0, candidate="0x0", commitment=ZERO, blocked=False):
        state = self.state()
        num = int(state["next"]) + 1
        self.send(
            "controller",
            "propose",
            self.org,
            int(state["generation"]),
            kind,
            value,
            candidate,
            commitment,
            self.now() + 400,
        )
        self.until(lambda: self.now() >= int(self.state()["motions"][0]["ready"]))
        self.send("guardian", "ratify", self.org, num, expected=not blocked)
        return num

    def spend(self, role, kind, payee, amount, artifact, hold=False):
        state = self.state()
        g = int(state["generation"])
        idx = len(state["mandates"])
        id = digest([self.pin, idx, g, payee, artifact])
        self.send(
            "controller",
            "grant",
            self.org,
            g,
            5 if role == "procA" else 6,
            self.addr[payee],
            kind,
            amount,
            amount,
            self.now() + 300,
        )
        self.send(role, "reserve", self.org, g, id, idx, amount, self.now() + 240)
        self.send(
            "controller" if kind == 3 else "verifier",
            "approve" if kind == 3 else "verify",
            self.org,
            id,
            artifact,
        )
        if not hold:
            self.send("relay", "settle", self.org, id)
        return id

    def trade(self, n, c, g, procure=False):
        name = "customer" + str(n)
        buyer = self.new(name, "buyer")
        task = self.call("intent")
        roster = self.state(1)
        gen = int(roster["generation"])
        directory = self.call("directory", org=self.org, generation=gen)
        need(directory["org"] == self.org and directory["generation"] == gen, "discovery")
        offers = self.call("market")
        offers.sort(key=lambda x: x["price"])
        usable = [p for p in offers if p["capacity"] >= len(task["pieces"])]
        if not usable:
            return None
        bid = usable[0]
        decision = None
        if procure and len(usable) == 2:
            from planner import recommend

            decision = recommend(usable)
            bid = usable[decision["choice"] - 1]
        quote = self.call("planner", **task, cost=bid["price"] + 10)
        if not (0 < quote < min(task["avoided_cost"], task["alternative"])):
            return None
        terms = dict(buyer=buyer, org=self.org, task=task, bids=offers, quote=quote, generation=gen)
        if decision:
            terms["decision"] = decision
        job = digest([self.pin, terms])
        inputs = {}
        if procure:
            need(
                int(roster["earnings"]["value"])
                >= bid["price"]
                > int(roster["contributed"]) - int(roster["protected"]),
                "earned capital",
            )
            inputs["input"] = self.call("supplier", **task)
            need(self.call("check", **task, bins=inputs["input"]), "bad supplier")
            terms["procurement"] = self.spend(
                "procA", 1, bid["supplier"], bid["price"], digest(inputs)
            )
            job = digest([self.pin, terms])
        layout = self.call("production", **task, **inputs)
        need(self.call("check", **task, bins=layout), "invalid work")
        artifact = digest(layout)
        record = dict(
            id=job, generation=gen, terms=terms, artifact=artifact, amount=quote, bins=layout
        )
        link = Link(self, c, g, record)
        for i in range(5):
            link.step(i)
        planner = "founder" if gen == 1 else "planner"
        self.send(planner, "offer", self.org, gen, job, buyer, quote, self.now() + 300)
        self.send("verifier", "verify", self.org, job, artifact)
        link.step(5)
        # The buyer installs a single exact order locally. The ALink envelope
        # alone does not authorize payment or convey any signing capability.
        permit = [self.org, job, quote, artifact]
        home = self.d / ("person-" + name)
        with (home / "permit").open("x") as f:
            json.dump(permit, f)
        loss = procure or self.recovery_matrix
        origin = n % 4
        ack = self.send(name, "pay", *permit, seat=origin, lost=loss)
        if loss:
            # Suppress the receipt before the client can observe it. Rebuild
            # from the durable request and another validator's transaction data.
            del ack
            self.kill("directory")
            self.kill("market")
            self.kill("planner")
            self.kill("consumer")
            # Both implementations recheck the signed prefix before querying
            # another validator. TS mailboxes keep keys in their own DER format.
            alternate = {"python": "rust", "rust": "python"}.get(g, g)
            link.replay(alternate, 6)
            link.g = alternate
            reader = (origin + 1) % 5
            self.until(lambda: int(self.read(reader, "/accounts/" + buyer)["sequence_number"]) == 1)
            pending = json.loads((self.d / ("pending-" + name + ".json")).read_bytes())
            tx = self.read(reader, "/transactions/by_hash/" + pending["hash"])
            payload = tx["payload"]
            publisher, method = payload["function"].split("::", 1)
            arguments = payload["arguments"]
            need(
                tx["success"]
                and tx["hash"] == pending["hash"]
                and address(tx["sender"]) == address(buyer)
                and address(publisher) == address(self.addr["publisher"])
                and method == "agent_org::pay"
                and address(arguments[0]) == address(self.org)
                and arguments[1:] == ["0x" + job, str(quote), "0x" + artifact],
                "unbound settlement",
            )
            ack = dict(hash=tx["hash"], version=int(tx["version"]))
            self.log("recovered", id=job, version=ack["version"], original=g)
            record["recovered_by"] = alternate
            record["reader"] = reader
            duplicate = self.send(name, "pay", *permit, expected=False)
            record["rejected_retry"] = duplicate["version"]
        record["conversation"] = link.settle(ack)
        if loss:
            link.replay(g, 8)
        record["tx"] = ack["hash"]
        record["version"] = ack["version"]
        once, slots = self.call("consumer", id=job, bins=layout)
        if loss:
            self.kill("consumer")
        twice, after = self.call("consumer", id=job, bins=layout)
        need(once == 1 and twice == 0 and slots == after, "duplicate installation")
        record["machine_slots"] = after
        self.orders.append(record)
        put(self.out / "orders.json", self.orders)
        return record

    def race(self):
        barrier = threading.Barrier(2)
        deadline = self.now() + 200
        for i in range(2):
            self.send(
                "controller",
                "grant",
                self.org,
                1,
                5 + i,
                self.addr["mill"],
                1,
                80,
                100,
                deadline + 60,
            )
        self.until(lambda: int(self.read(1)["ledger_version"]) >= self.receipts[-1]["version"])

        def bid(i):
            return self.send(
                ["procA", "procB"][i],
                "reserve",
                self.org,
                1,
                digest([self.pin, "race", i]),
                i,
                [70, 60][i],
                deadline,
                seat=i,
                expected=None,
                barrier=barrier,
            )

        with cf.ThreadPoolExecutor(2) as pool:
            rows = list(pool.map(bid, [0, 1]))
        need(sum(r["success"] for r in rows) == 1, "aggregate exposure")
        i = int(rows[1]["success"])
        id = digest([self.pin, "race", i])
        need(int(self.state()["held"]) == [70, 60][i], "reservation")
        self.send("controller", "revoke", self.org, 1 - i)
        self.send(
            ["procA", "procB"][1 - i],
            "reserve",
            self.org,
            1,
            digest("revoked"),
            1 - i,
            1,
            deadline,
            expected=False,
        )
        # An authenticated capacity report remains a liability through succession.
        result = digest(self.call("market"))
        self.send("verifier", "verify", self.org, id, result)
        self.send("relay", "settle", self.org, id, expected=False)
        self.send("controller", "approve", self.org, id, result)
        return id

    def experiment(self):
        self.recovery_matrix = os.environ.get("LIBRA2_RECOVERY_MATRIX") == "1"
        self.orders = []
        self.form()
        put(self.out / "charter.json", self.charter)
        for who in ("relay", "mill", "press"):
            self.new(who)
        need(
            self.call("planner", pieces=[1], cost=100, avoided_cost=4, alternative=3) == 0,
            "refusal",
        )
        pairs = list(itertools.product(TOOLS, repeat=2))
        first = self.trade(0, *pairs[0])
        need(first, "no initial trade")
        race = self.race()
        for i in [5, 6]:
            self.kill("v" + str(i))
        for role in ("directory", "planner", "market"):
            self.kill(role)
        sealed = [
            self.d / "operator-0",
            self.d / "person-founder",
            self.d / ("link-" + first["id"]),
            self.d / "service-planner",
            self.d / "service-directory",
            self.d / "service-market",
            self.d / "nodes/5",
            self.d / "nodes/6",
        ]
        for p in sealed:
            p.rename(p.with_suffix(".offline"))
            p.with_suffix(".offline").chmod(0)
        lost = int(self.read()["ledger_version"])
        epoch = self.epoch()
        self.log("founder offline", version=lost, epoch=epoch)
        self.until(lambda: int(self.read()["ledger_version"]) > lost + 4)
        self.kill("v4")
        time.sleep(3)
        old = [int(self.read(i)["ledger_version"]) for i in range(4)]
        time.sleep(6)
        need(old == [int(self.read(i)["ledger_version"]) for i in range(4)], "four seats advanced")
        self.nodes([4])
        self.until(lambda: int(self.read()["ledger_version"]) > max(old) + 5, 180)
        state = self.state(2)
        need(
            state["charter"] == "0x" + digest(self.charter)
            and int(state["open"]) == 1
            and int(state["held"]) in (60, 70),
            "lost terms",
        )
        put(self.out / "outstanding.json", state)
        self.new("planner")
        self.motion(1, 0, self.addr["planner"])
        appointment = self.receipts[-1]["version"]
        self.send("relay", "settle", self.org, race)
        self.send("relay", "settle", self.org, race, expected=False)
        self.send(
            "procA", "reserve", self.org, 2, digest("stale"), 0, 1, self.now() + 45, expected=False
        )
        # First new order uses Rust, migrating to Python on lost response.
        second = self.trade(1, *pairs[1], procure=True)
        need(second and lost < appointment < second["version"], "post-loss engagement")
        self.spend("procB", 2, "maker", 5, second["artifact"])
        for i, pair in enumerate(pairs[2:], 2):
            need(self.trade(i, *pair), "voluntary refusal")
        self.until(lambda: self.epoch() >= epoch + 2, 160)
        pending = self.spend("procB", 3, "verifier", 3, second["artifact"], hold=True)
        # Restore the stale founder only. No founder keys took part in recovery.
        for p in sealed:
            q = p.with_suffix(".offline")
            q.chmod(0o700)
            if p.name == "person-founder":
                q.rename(p)
        for op, args in [
            ("offer", [2, digest("obsolete"), self.addr["customer1"], 1, self.now() + 45]),
            ("propose", [2, 3, 1000, "0x0", digest("rewrite"), self.now() + 40]),
            ("propose", [2, 1, 0, self.addr["founder"], ZERO, self.now() + 40]),
            ("revoke", [0]),
            ("reserve", [2, digest("old"), 0, 1, self.now() + 30]),
            ("pay", [second["id"], second["amount"], second["artifact"]]),
            ("expire", [pending]),
        ]:
            self.send("founder", op, self.org, *args, expected=False)
        self.motion(3, 100, commitment=digest([self.charter, "renewal"]))
        self.motion(2, 5)
        self.motion(6)
        num = self.motion(7, blocked=True)
        self.send("relay", "settle", self.org, pending)
        state = self.state()
        put(self.out / "treasury.json", state)
        self.send("guardian", "ratify", self.org, num)
        self.send(
            "planner",
            "offer",
            self.org,
            6,
            digest("retired"),
            self.addr["customer1"],
            1,
            self.now() + 45,
            expected=False,
        )
        final = self.state()
        need(
            int(final["status"]) == 3 and int(final["held"]) == int(final["open"]) == 0,
            "unresolved",
        )
        revenue = sum(x["amount"] for x in self.orders)
        costs = [
            sum(
                int(j["price"])
                for j in final["jobs"]
                if int(j["kind"]) == i and int(j["state"]) == 2
            )
            for i in (1, 2, 3)
        ]
        need(int(final["distributed"]) == 11 + revenue - sum(costs), "balance sheet")
        horizon = max(x["version"] for x in self.receipts)
        self.until(lambda: min(int(self.read(i)["ledger_version"]) for i in range(5)) > horizon + 2)
        put(self.out / "balances.json", {role: self.balance(role) for role in self.addr})
        put(self.out / "final.json", final)
        put(
            self.out / "outcome.json",
            dict(
                recovery_matrix=self.recovery_matrix,
                organization=self.org,
                loss=lost,
                appointment=appointment,
                arrival=second["version"],
                epoch_loss=epoch,
                epoch_end=self.epoch(),
                halt=old,
                capital=11,
                revenue=revenue,
                procurement=costs[0],
                production=costs[1],
                verification=costs[2],
                surplus=revenue - sum(costs),
                distributed=int(final["distributed"]),
                accounts=self.addr,
                opening_sponsorship=100_000_000_000,
            ),
        )

    def run(self):
        try:
            self.experiment()
        finally:
            self.close()
            for n in (5, 6):
                path = self.d / "nodes" / str(n)
                if path.with_suffix(".offline").exists():
                    path.with_suffix(".offline").chmod(0o700)
                    path.with_suffix(".offline").rename(path)
            for f in self.d.rglob("*.offline"):
                if f.is_dir():
                    f.chmod(0o700)
            put(self.out / "native.json", sorted(self.receipts, key=lambda r: r["version"]))
            self.consensus_trace()
        proof = audit(self.out, self.receipts)
        from report import reconcile

        put(self.out / "reconciliation.json", reconcile(self.out))
        (R / "cooperative").write_text(self.name)
        print("VERIFIED", self.name, len(self.orders), len(proof["relationships"]))


if __name__ == "__main__":
    Company().run()
