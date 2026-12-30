"""Chain-4 deployment, competing planners, participant loss and recovery."""

from protocol import *
from proof import certified, affordable
import signal, shutil, socket, select, threading, subprocess as sp
from concurrent.futures import ThreadPoolExecutor

sys.path[:0] = [
    str(BASE.parent / x) for x in ("institution", "independent", "exchange")
]
from native import Lab, R, V, L, BIN, sandbox, put
from replay import audit
from federation import issue
from readiness import caught_up

ZERO = "0x" + "00" * 32


def policy(name):
    if name in ("mill", "yard", "late"):
        return "register begin deliver leave transfer split combine retire"
    if name.startswith("owner"):
        return "open rotate close"
    if name.startswith("agent"):
        return "reserve"
    if name in ("primary", "backup"):
        return "review challenge"
    if name == "publisher":
        return "init admit"
    if name == "consumer":
        return "consume"
    return "expire resolve settle"


class LastLot(Lab):
    def start_signer(self, name):
        d = self.d / ("person-" + name)
        cfg = dict(
            address=self.addr[name],
            allow=policy(name).split(),
            target=self.target,
            vendors=[self.addr[k] for k in ("mill", "yard", "late")],
            consumers=[ZERO, self.addr["consumer"]],
            wallet=int(name[-1]) if name.startswith("agent") else 0,
        )
        if not (d / "policy").exists():
            put(d / "policy", cfg)
        else:
            require(json.loads((d / "policy").read_text()) == cfg)
        with (self.d / (name + ".log")).open("ab") as log:
            self.signers[name] = sp.Popen(
                sandbox(
                    d / "sign.sb",
                    os.environ["LIBRA2_SIGNER_PY"],
                    "-B",
                    BASE / "sign14.py",
                ),
                cwd=d,
                stdin=sp.PIPE,
                stdout=sp.PIPE,
                stderr=log,
                env=dict(
                    PATH="/usr/bin:/bin",
                    PYTHONNOUSERSITE="1",
                    PYTHONPATH=str(BASE.parents[2] / "libra2-python-sdk"),
                ),
            )

    def drop(self, name, permanent=False):
        proc = self.signers.pop(name)
        proc.terminate()
        proc.wait(8)
        if permanent:
            (self.d / ("person-" + name) / "secret").unlink()
        self.log("signer-stopped", role=name, permanent=permanent)

    def sign(self, name, **data):
        if (
            data["mode"] == "new"
            or name == "seed"
            or data.get("op") == "publish_package_txn"
        ):
            return super().sign(name, **data)
        p = self.signers[name]
        p.stdin.write(
            encode([data["op"], list(data["args"]), data["seq"], data["exp"]]) + b"\n"
        )
        p.stdin.flush()
        require(select.select([p.stdout], [], [], 15)[0])
        line = p.stdout.readline()
        require(line, name + " signer")
        return json.loads(line)

    def send(self, *args, **kwargs):
        checkpoint = max((t["version"] for t in self.receipts), default=0)
        rec = super().send(*args, **kwargs)
        if not kwargs.get("barrier") and rec["function"] in (
            "reserve",
            "review",
            "settle",
        ):
            sample = {}
            for seat in range(7):
                child = self.children.get("v" + str(seat))
                if child is not None and child.poll() is None:
                    row = sp.run(
                        ["/bin/ps", "-o", "rss=,time=", "-p", str(child.pid)],
                        capture_output=True,
                        text=True,
                    ).stdout.split()
                    if len(row) == 2:
                        sample[seat] = dict(rssKiB=int(row[0]), processCPU=row[1])
            rec["validatorSamples"] = sample
        # Rebuild a lost response using only sender and sequence at another node.
        if kwargs.get("lost"):
            # Account-history indexing is optional. Scan a bounded committed
            # prefix after the previous checkpoint at a different validator.
            found = []
            cursor = checkpoint + 1

            def recover():
                nonlocal cursor
                if cursor > int(self.read(1)["ledger_version"]):
                    return False
                require(cursor <= checkpoint + 2048)
                rows = self.read(1, f"/transactions?start={cursor}&limit=50")
                for row in rows:
                    require(int(row["version"]) == cursor)
                    cursor += 1
                    if (
                        row.get("type") == "user_transaction"
                        and row["sender"][2:].zfill(64) == rec["sender"]
                        and int(row["sequence_number"]) == rec["sequence"]
                    ):
                        found.append(row["hash"])
                        return True
                return False

            self.until(recover, 30)
            require(found == [rec["hash"]])
            put(
                self.out / "recovery.json",
                dict(
                    checkpoint=checkpoint,
                    seat=1,
                    hashes=found,
                    sequence=rec["sequence"],
                    sender=rec["sender"],
                ),
            )
            self.log("recovered-by-sequence", sequence=rec["sequence"])
        v = certified(self.out, rec, True)
        if "state" in v:
            require(v["module"].removeprefix("0x") == self.target.removeprefix("0x"))
            self.state14 = v["state"]
            # Only commit verified funding records to the portable evidence store.
            if rec["function"] == "reserve":
                key = self.state14["jobs"][-1]["terms"]
                put(
                    self.out / ("funded-" + key + ".json"),
                    dict(agreement=self.agreements[key], receipt=rec),
                )
        return rec

    def wire(self, role):
        d = self.home / role
        return sandbox(
            d / "network.sb", *command(self.languages[role], ".", self.ports[role])
        )

    def serve(self, role):
        d = self.home / role
        with (self.d / (role + ".net")).open("ab") as f:
            child = sp.Popen(
                sandbox(d / "network.sb", sys.executable, "-B", BASE / "protocol.py"),
                stdout=sp.PIPE,
                stderr=f,
                cwd=d,
                start_new_session=True,
            )
        self.workers[role] = child
        require(
            select.select([child.stdout], [], [], 20)[0]
            and child.stdout.readline() == b"READY\n",
            role + " transport",
        )

    def stop_server(self, role):
        p = self.workers.pop(role)
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGTERM)
        p.wait(6)

    def rpc(self, b, s, m, p):
        d = self.home / b
        stock = []
        for i, r in enumerate(self.state14["stock"]):
            stock.append(dict(r, seller=self.names[r["owner"]], lot=i))
        claims = {
            j["terms"]: dict(
                version=max(t["version"] for t in self.receipts), stage=j["stage"]
            )
            for j in self.state14["jobs"]
        }
        put(self.home / s / "view.json", dict(stock=stock, claims=claims))
        schema(m, p)
        cmd = sandbox(
            d / "network.sb", *command(self.languages[b], ".", self.ports[s]), s
        )
        reply = sp.run(
            cmd, input=encode([m, p]) + b"\n", cwd=d, timeout=55, capture_output=True
        )
        require(reply.returncode == 0, (m, reply.stderr[-450:]))
        q, r = json.loads(reply.stdout)
        a = verify(q, self.group["peers"][b]["key"])
        v = verify(r, self.group["peers"][s]["key"])
        require(
            a["version"] == v["version"] == VERSION
            and v["request"] == digest(q)
            and a["params"] == p
        )
        self.dialogs.append([q, r])
        return schema(m, v["result"], True)

    def enroll(self):
        self.home = self.d / "channels"
        names = [
            "buyer0",
            "buyer1",
            "buyer2",
            "mill",
            "yard",
            "late",
            "gateway",
            "spare",
            "backup",
            "primary",
            "relay",
        ]
        i = self.index
        self.languages = {b: LANG[(i + k) % 3] for k, b in enumerate(names)}
        self.languages.update(
            buyer2=LANG[i % 3],
            late=LANG[(i + 1) % 3],
            buyer0=LANG[i % 3],
            buyer1=LANG[(i + 1) % 3],
            mill=LANG[i % 3],
            yard=LANG[(i + 2) % 3],
        )
        self.group = issue(self.home, names, self.pin)
        sockets = []
        self.ports = {}
        for role in names:
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            sockets.append(sock)
            self.ports[role] = sock.getsockname()[1]
        for role in names:
            d = self.home / role
            (d / "config.json").write_bytes(
                encode(
                    dict(
                        self.group,
                        actor=role,
                        alink=VERSION,
                        language=self.languages[role],
                        port=self.ports[role],
                    )
                )
            )
            rule = (
                L / "loopback.sb"
            ).read_text() + f'\n(deny file-read-data file-write* (subpath "{V}/private"))\n(deny file-write* (subpath "{V}"))\n(allow file-read-data file-write* (subpath "{d}"))\n'
            (d / "network.sb").write_text(rule)
        for s in sockets:
            s.close()
        for n in ("mill", "yard", "gateway", "primary"):
            self.serve(n)
        put(self.out / "peers.json", dict(self.group, languages=self.languages))

    def setup_lot(self):
        self.setup()
        (self.out / "proofs").mkdir()
        self.new("seed", fund=False)
        self.new("publisher")
        self.target = self.addr["publisher"] + "::lot"
        dest = self.d / "lot.json"
        sp.run(
            sandbox(
                L / "offline.sb",
                BIN / "libra2",
                "move",
                "build-publish-payload",
                "--package-dir",
                BASE / "market",
                "--named-addresses",
                "institution=" + self.addr["publisher"],
                "--included-artifacts",
                "none",
                "--json-output-file",
                dest,
                "--skip-fetch-latest-git-deps",
                "--assume-yes",
            ),
            check=True,
            timeout=300,
        )
        self.send(
            "publisher",
            "publish_package_txn",
            *[x["value"] for x in json.loads(dest.read_text())["args"]],
        )
        for name in (
            "owner0",
            "owner1",
            "owner2",
            "agent2",
            "agentB2",
            "agentC2",
            "agent0",
            "agent1",
            "agentB0",
            "agentB1",
            "agentC0",
            "agentC1",
            "agentD0",
            "agentD1",
            "agentE0",
            "agentE1",
            "agentF0",
            "agentF1",
            "mill",
            "yard",
            "late",
            "primary",
            "backup",
            "enterprise",
            "relay",
            "spare",
            "consumer",
        ):
            self.new(name)
        self.names = {v[2:]: k for k, v in self.addr.items()}
        for name in list(self.addr)[1:]:
            self.start_signer(name)
        self.send(
            "publisher",
            "init",
            self.pin,
            *[self.addr[k] for k in ("primary", "backup", "enterprise")],
        )
        for i in range(3):
            self.send(
                "owner" + str(i),
                "open",
                self.addr["agent" + str(i)],
                4000000,
                3650000 if i < 2 else 1000000,
                3900000,
            )
        for n, qty, grade, rate in [("mill", 100, 1, 70000), ("yard", 420, 2, 85000)]:
            self.send("publisher", "admit", self.addr[n], qty)
            self.send(n, "register", digest([self.pin, n]), grade, qty, rate)
        self.enroll()
        put(self.out / "identities.json", self.addr)
        self.agreements = {}
        self.decisions = []
        self.used = []
        self.indexes = ["agent0", "agent1", "agent2"]

    def negotiate(self, i, lot, count, ttl=180, consumer=ZERO):
        s = self.state14["stock"][lot]
        seller = self.names[s["owner"]]
        b = "buyer" + str(i)
        gateway = "gateway" if "gateway" in self.workers else "spare"
        self.rpc(b, gateway, "link.negotiate", dict(version=VERSION))
        rows = self.rpc(b, gateway, "inventory.discover", dict(grade=s["grade"]))[
            "rows"
        ]
        require(dict(s, lot=lot, seller=seller) in rows)
        req = dict(lot=lot, revision=s["revision"], pieces=count, bid=0)
        ask = self.rpc(b, seller, "quote.request", req)
        q = self.rpc(b, seller, "quote.request", dict(req, bid=ask["rate"] - 5000))
        w = self.state14["wallets"][i]
        price = q["rate"] * count + q["fee"] + q["admin"]
        decision = affordable(w, price, self.balance(self.indexes[i]))
        self.decisions.append(decision)
        require(decision["approved"])
        a = dict(
            q,
            pin=self.pin,
            wallet=i,
            mandate=w["revision"],
            source=s["source"],
            length=s["remaining"],
            deadline=self.now() + ttl,
            method="cut-v1",
            consumer=consumer,
            profile=VERSION,
            primary=self.addr["primary"],
            backup=self.addr["backup"],
            enterprise=self.addr["enterprise"],
        )
        key = digest(a)
        self.agreements[key] = a
        return [
            i,
            w["revision"],
            lot,
            s["revision"],
            self.addr[seller],
            count,
            q["rate"],
            a["deadline"],
            consumer,
            key,
        ]

    def now(self):
        return int(self.read()["ledger_timestamp"]) // 1000000

    def until_time(self, t):
        self.until(lambda: self.now() > t, 40)

    def rotate(self, i):
        new = "agent" + "BCDEF"[self.state14["wallets"][i]["revision"] - 1] + str(i)
        self.send(
            "owner" + str(i),
            "rotate",
            i,
            self.state14["wallets"][i]["revision"],
            self.addr[new],
        )
        self.indexes[i] = new

    def job(self, id):
        return self.state14["jobs"][id]

    def check_job(self, id, bad=False):
        j = self.job(id)
        k = j["terms"]
        a = self.agreements[k]
        units = j["units"]
        delivery = dict(
            units=units,
            parts=[20] * units,
            loss=units,
            artifact="01" * 32 if bad else artifact(k, units),
        )
        seller = a["seller"]
        self.send(seller, "deliver", id, k, delivery["artifact"])
        self.send(seller, "deliver", id, k, delivery["artifact"], expected=False)
        p = dict(agreement=a, delivery=delivery)
        start = time.monotonic()
        v = self.rpc(seller, "backup", "verify.request", p)
        self.checks.append(
            dict(elapsed=round(1000 * (time.monotonic() - start)), result=v)
        )
        if bad:
            self.send(
                "backup",
                "review",
                id,
                delivery["artifact"],
                digest(self.dialogs[-1][1]),
                units * a["rate"],
                expected=False,
            )
        self.send(
            "backup",
            "review",
            id,
            delivery["artifact"],
            digest(self.dialogs[-1][1]),
            v["result"],
        )
        if bad:
            self.rotate(2)
            self.send("relay", "resolve", id)

    def pay(self, id, lost=False):
        j = self.job(id)
        self.until_time(j["challenge_until"])
        self.send("spare", "settle", id, j["terms"], lost=lost)
        self.send("relay", "settle", id, j["terms"], expected=False)
        if j["consumer"] != ZERO[2:] and self.job(id)["stage"] == 5:
            self.send("consumer", "consume", id, j["artifact"])
            self.send("consumer", "consume", id, j["artifact"], expected=False)
            with sqlite3.connect(self.d / "queue") as db:
                db.execute(
                    "create table if not exists cuts(k text primary key, artifact text)"
                )
                for _ in range(2):
                    db.execute(
                        "insert or ignore into cuts values(?,?)",
                        (j["terms"], j["artifact"]),
                    )
                self.used = db.execute("select * from cuts order by k").fetchall()

    def run(self, index):
        self.index = index
        self.signers = {}
        self.workers = {}
        self.dialogs = []
        self.checks = []
        print(self.name, flush=True)
        try:
            self.setup_lot()
            self.experiment()
        finally:
            for a in list(self.workers):
                self.stop_server(a)
            for a in list(self.signers):
                self.drop(a)
            self.close()
        self.consensus_trace()
        audit(self.out, self.receipts)
        return self.name

    def trial(self, i, lot, count, units=0, bad=False, vanish=False, consume=False):
        k = len(self.state14["jobs"])
        args = self.negotiate(
            i,
            lot,
            count,
            12 if not units or vanish else 180,
            self.addr["consumer"] if consume else ZERO,
        )
        self.send(self.indexes[i], "reserve", *args)
        n = args[4]
        seller = self.names[n[2:]]
        if not units:
            self.drop(seller)
            self.until_time(args[-3])
            self.send("relay", "expire", k)
            self.start_signer(seller)
            return
        if k == 2:
            self.send("yard", "begin", k, args[-1], units, expected=False)
            self.send(seller, "leave", expected=False)
            self.send(seller, "retire", lot, args[3], expected=False)
        self.send(seller, "begin", k, args[-1], units)
        if vanish:
            self.drop(seller, True)
            self.stop_server(seller)
            self.until_time(args[-3])
            self.send("relay", "expire", k)
            self.send("relay", "expire", k, expected=False)
            self.send("owner" + str(i), "close", i, expected=False)
            return
        self.check_job(k, bad)
        self.pay(k)

    def experiment(self):
        # Both participants have different signers, treasury principals and independent quotes.
        self.rotate(0)
        self.rotate(1)
        recipient = ZERO if self.index % 2 == 0 else self.addr["consumer"]
        bids = [self.negotiate(i, 0, 3, consumer=recipient) for i in range(2)]
        self.send("agent0", "reserve", *bids[0], expected=False)
        barrier = threading.Barrier(2)

        def attempt(i):
            return self.send(
                self.indexes[i],
                "reserve",
                *bids[i],
                seat=i,
                barrier=barrier,
                expected=None,
            )

        with ThreadPoolExecutor(2) as pool:
            race = list(pool.map(attempt, range(2)))
        require(sum(t["success"] for t in race) == 1)
        win = self.job(0)["wallet"]
        lose = 1 - win
        require(race[win]["success"] and self.state14["wallets"][lose]["held"] == 0)
        key = bids[win][-1]
        self.send("owner" + str(win), "close", win, expected=False)
        self.rotate(win)
        self.send("mill", "begin", 0, key, 3)
        self.rotate(win)
        # The owner, all of its planner keys, primary verifier and original directory go away.
        for n in list(self.signers):
            if (
                n in ("owner" + str(win), "primary")
                or n.startswith("agent")
                and n.endswith(str(win))
            ):
                self.drop(n, True)
        self.stop_server("primary")
        self.stop_server("gateway")
        for role in ("gateway", "primary", "buyer" + str(win)):
            shutil.rmtree(self.home / role)
        self.serve("spare")
        self.serve("backup")
        recovery = self.rpc("backup", "spare", "agreement.recover", {"terms": key})
        require(recovery["stage"] == 2)
        # Recreate the agreement from the public, pinned proof and the signed
        # counteroffer without the old customer process, directory or local map.
        del self.agreements[key]
        funded = json.loads((self.out / ("funded-" + key + ".json")).read_bytes())
        snapshot = certified(self.out, funded["receipt"])["state"]
        j = snapshot["jobs"][0]
        a = funded["agreement"]
        require(digest(a) == key == j["terms"] and j["stage"] == 1)
        require(j["escrow"] == a["rate"] * a["pieces"] + a["fee"] + a["admin"])
        require(
            any(
                q["body"]["method"] == "quote.request"
                and all(
                    a[k] == v
                    for k, v in verify(r, self.group["peers"]["mill"]["key"])[
                        "result"
                    ].items()
                )
                for q, r in self.dialogs
                if q["body"]["to"] == "mill"
            )
        )
        self.agreements[key] = a
        self.check_job(0)
        self.split(4)
        held = self.halted()
        t = time.monotonic()
        self.split(7)
        self.kill("v5")
        self.kill("v6")

        def progress():
            try:
                return (
                    min(int(self.read(i)["ledger_version"]) for i in range(5))
                    > max(held) + 5
                )
            except OSError:
                return False

        self.until(progress, 120)
        resumed = [int(self.read(i)["ledger_version"]) for i in range(5)]
        put(
            self.out / "outage.json",
            dict(
                four=held,
                five=resumed,
                recoveryMs=round(1000 * (time.monotonic() - t)),
                winner=win,
            ),
        )
        self.rotate(lose)
        self.pay(0, lost=True)
        self.nodes([5, 6])
        # The loser chooses a one-piece compatible redesign at a separately priced yard.
        over = [
            lose,
            3,
            1,
            1,
            self.addr["yard"],
            4,
            85000,
            self.now() + 60,
            ZERO,
            digest(["risk", key]),
        ]
        self.send(self.indexes[lose], "reserve", *over, expected=False)
        require(
            not affordable(
                self.state14["wallets"][lose], 420000, self.balance(self.indexes[lose])
            )["approved"]
        )
        if self.state14["stock"][1]["rate"] + 80000 < 190000:
            self.trial(lose, 1, 1, 1, consume=True)
        else:
            self.log("declined-alternative", buyer=lose)
        self.send(
            "yard", "split", 1, 1, 42, digest([self.pin, "stale"]), expected=False
        )
        self.send("yard", "split", 1, 2, 42, digest([self.pin, "split"]))
        self.send("yard", "transfer", 2, 1, self.addr["mill"])
        self.send("mill", "transfer", 2, 2, self.addr["yard"])
        self.send("yard", "combine", 1, 3, 2, 3)
        self.send(
            "late", "register", digest([self.pin, "new"]), 1, 150, 65000, expected=False
        )
        self.send("publisher", "admit", self.addr["late"], 150)
        self.send("late", "register", digest([self.pin, "new"]), 1, 150, 65000)
        self.serve("late")
        self.rpc("buyer2", "late", "capability.describe", dict(version=VERSION))
        # Three independent supplier implementations per deployment.
        self.trial(2, 0, 1, 1, consume=True)
        self.trial(2, 3, 3, 2, consume=True)
        self.trial(2, 1, 2)
        self.trial(2, 1, 2, 1, bad=True)
        self.trial(2, 1, 2, 1, vanish=True)
        self.trial(2, 3, 1, 1, consume=True)
        self.send("late", "retire", 3, self.state14["stock"][3]["revision"])
        self.send("late", "leave")
        self.send("owner" + str(lose), "close", lose)
        # Restart each surviving signer and service from its own journal.
        for n in list(self.signers):
            self.drop(n)
            self.start_signer(n)
        for n in list(self.workers):
            self.stop_server(n)
            # A recently closed port may still be in TIME_WAIT. Rediscover
            # the endpoint while preserving the identity and replay journal.
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                self.ports[n] = sock.getsockname()[1]
                cfg = self.home / n / "config.json"
                cfg.write_bytes(
                    encode(dict(json.loads(cfg.read_bytes()), port=self.ports[n]))
                )
            self.serve(n)
        self.send("relay", "settle", 0, key, expected=False)
        require(
            self.rpc("backup", "spare", "agreement.recover", dict(terms=key))["stage"]
            == 5
        )
        self.receipts.sort(key=lambda r: r["version"])
        self.until(lambda: caught_up(self.read, self.receipts[-1]["version"]), 210)
        for name, value in dict(
            native=self.receipts,
            market=self.state14,
            balances={a: self.balance(a) for a in self.addr},
            agreements=self.agreements,
            dialogs=self.dialogs,
            checks=self.checks,
            wallet=self.decisions,
            queue=self.used,
        ).items():
            put(self.out / (name + ".json"), value)


if __name__ == "__main__":
    idx = int(sys.argv[1])
    name = LastLot().run(idx)
    with (R / "campaigns").open("a") as f:
        f.write(name + "\n")
