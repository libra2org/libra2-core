"""Deployment, workload scheduling, faults and read-only postmortem collection."""

import os, sys, json, signal, socket, select, sqlite3, time, subprocess as sp
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE.parent / "institution"), str(BASE.parent / "independent")]
from native import Lab, R, L, V, BIN, sandbox, put, need
from replay import audit
from federation import issue, encode


class Exchange(Lab):
    def init(self):
        self.setup()
        print("deployment", self.name, flush=True)
        self.new("seed", fund=False)
        self.new("publisher")
        self.target = self.addr["publisher"] + "::exchange"
        dest = self.d / "payload.json"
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
        self.home = self.d / "peers"
        self.buyers = ["buyer" + str(i) for i in range(self.count)]
        self.wallets = ["wallet" + str(i) for i in range(self.count)]
        self.primary = ["gate" + str(i) for i in range(self.count)]
        self.spares = ["spare" + str(i) for i in range(self.count)]
        policy = dict(
            mill=["found", "catalog", "deliver"],
            yard=["found", "catalog", "deliver"],
            verifier=["found", "certify"],
            customer=["purchase"],
            relay=["settle"],
            trial=["found", "restrict", "succeed", "close"],
            pilot=["reserve", "catalog", "cancel"],
            successor=["catalog"],
            g0=["vote"],
            g1=["vote"],
            g2=[],
        )
        for w in self.wallets:
            policy[w] = ["found", "reserve"]
        self.services = (
            ["broadcast", "north", "south", "observer"]
            + [a for a in policy if a not in ("pilot", "g2")]
            + self.primary
            + self.spares
        )
        roles = self.services + self.buyers + ["pilot", "g2"]
        for a in policy:
            self.new(a)
        group = issue(self.home, roles, self.pin)
        for p in group["peers"].values():
            p.pop("price")
        sockets = []

        def port():
            s = socket.socket()
            s.bind(("127.0.0.1", 0))
            sockets.append(s)
            return s.getsockname()[1]

        group.update(
            ports={r: port() for r in roles},
            activate={r: port() for r in self.spares},
            addresses=self.addr,
            buyers=self.buyers,
            nodes=self.apis[:5],
            target=self.target,
        )
        put(self.out / "public.json", group)
        for role in roles:
            d = self.home / role
            (d / "config.json").write_bytes(encode(dict(group, actor=role)))
            if role in policy:
                (self.d / ("person-" + role) / "secret").rename(d / "secret")
                (d / "policy").write_bytes(
                    encode(
                        dict(
                            allow=policy[role],
                            address=self.addr[role],
                            target=self.target,
                            org=self.addr["trial" if role == "pilot" else role],
                        )
                    )
                )
            rule = (
                L / "loopback.sb"
            ).read_text() + f'\n(deny file-read-data file-write* (subpath "{V}/private"))\n(deny file-write* (subpath "{V}"))\n(allow file-read-data file-write* (subpath "{d}"))\n'
            (d / "private.sb").write_text(rule)
        for s in sockets:
            s.close()

    def launch(self, role, server=True):
        d = self.home / role
        log = self.d / (role + ".log")
        env = {k: os.environ[k] for k in ("NODE", "LIBRA2_SIGNER_PY", "EXCHANGE_LINK")}
        env.update(PATH="/usr/bin:/bin", PYTHONNOUSERSITE="1", NODE_NO_WARNINGS="1", HOME=str(d))
        with log.open("ab") as f:
            cmd = sandbox(
                d / "private.sb",
                sys.executable,
                "-B",
                BASE / ("buyer.py" if role in self.buyers else "service.py"),
            )
            self.workers[role] = proc = sp.Popen(
                cmd,
                cwd=d,
                env=env,
                stdout=sp.PIPE if server else f,
                stderr=f,
                start_new_session=True,
            )
        if server:
            need(
                select.select([proc.stdout], [], [], 75)[0]
                and proc.stdout.readline() == b"READY\n",
                role + " " + log.read_text()[-500:],
            )
            print("ready", role, flush=True)
        return proc

    def stop(self):
        for p in self.workers.values():
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except (PermissionError, ProcessLookupError):
                if p.poll() is None:
                    p.terminate()
        for p in self.workers.values():
            p.wait(timeout=10)
        self.workers.clear()

    def facts(self, a, prefix):
        db = sqlite3.connect((self.home / a / "state.sqlite").as_uri() + "?mode=ro", uri=True)
        try:
            return [
                json.loads(r[0])
                for r in db.execute(
                    "select v from facts where substr(k,1,?)=? order by rowid",
                    (len(prefix), prefix),
                )
            ]
        finally:
            db.close()

    def experiment(self):
        for a in self.services:
            self.launch(a)
        start_time = time.monotonic()
        pilot = self.launch("pilot", False)
        need(pilot.wait(120) == 0, "pilot")
        self.kill("v5")
        self.kill("v6")
        start = int(self.read()["ledger_version"])
        self.until(lambda: int(self.read()["ledger_version"]) > start + 6)
        self.kill("v4")

        def heights():
            return [int(self.read(i)["ledger_version"]) for i in range(4)]

        time.sleep(4)
        before = heights()
        time.sleep(6)
        after = heights()
        put(self.out / "quorum.json", dict(five=start, four=before, after=after))
        need(before == after and min(before) > start, "quorum")
        self.nodes([4])
        self.until(
            lambda: min(int(self.read(i)["ledger_version"]) for i in range(5)) > max(after) + 5
        )
        for lane in range(0, self.count, 3):
            jobs = {b: self.launch(b, False) for b in self.buyers[lane : lane + 3]}
            for b, job in jobs.items():
                need(job.wait(280) == 0, b + " " + (self.d / (b + ".log")).read_text()[-640:])
                print("done", b, flush=True)
        need(
            all(
                not (self.home / g).exists() and self.workers[g].wait(timeout=10) == 0
                for g in self.primary
            ),
            "gateway loss",
        )
        put(
            self.out / "loss.json",
            dict(removed=self.primary, seconds=time.monotonic() - start_time),
        )
        self.stop()
        self.receipts.extend(self.facts("broadcast", "tx/"))
        self.receipts.sort(key=lambda r: r["version"])
        self.nodes([5, 6])
        self.until(
            lambda: self.ready()
            and min(self.versions()) > self.receipts[-1]["version"] + 6
            and self.epoch() >= 4,
            210,
        )
        put(self.out / "previews.json", self.facts("buyer0", "previews")[0])
        put(self.out / "native.json", self.receipts)
        put(self.out / "trades.json", [r for b in self.buyers for r in self.facts(b, "trade/")])
        put(self.out / "dialogs.json", {b: self.facts(b, "dialog/") for b in self.buyers})
        put(self.out / "queues.json", {b: self.facts(b, "queue/") for b in self.buyers})
        put(self.out / "balances.json", {a: self.balance(a) for a in self.addr})
        put(
            self.out / "books.json",
            {
                a: self.read(
                    0, "/accounts/" + self.addr[a] + "/resource/" + self.target + "::Book"
                )["data"]
                for a in self.wallets + ["mill", "yard", "trial", "verifier"]
            },
        )

    def run(self, count):
        self.count = count
        self.workers = {}
        active = R / "active-exchange"
        with active.open("x") as f:
            f.write(self.name + "\n")
        try:
            self.init()
            self.experiment()
        finally:
            try:
                self.stop()
            finally:
                self.close()
                active.unlink(missing_ok=True)
        self.consensus_trace()
        audit(self.out, self.receipts)
        (R / "exchange").write_text(self.name + "\n")


if __name__ == "__main__":
    Exchange().run(int(sys.argv[1]) if len(sys.argv) > 1 else 9)
