"""The forgotten order. One continuous native history on chain 4.

The original application authorizes an order for lot A under a finite precommitment.
The dispatch choice is sealed; the reply never arrives; the application, its preferred
gateway and its journals are gone. A genuinely different implementation, starting from an
empty directory, serves a second time-sensitive need while A is unresolved, then
discovers A from authenticated records without any identifier, reconciles, revokes, and
the customer leaves lawfully. The sealed truth is opened only after scoring.

    python forgotten.py <python|node> <held|posted> [index]
"""

import hashlib, http.client, json, os, secrets, shutil, signal, socket, subprocess as sp, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "standard"))
from switch import Switch
from lab22 import Industry, R, L, V, load, save, sandbox, caught_up
from roles import normalize, demand, ROUTES, ACTORS, CLIENTS, KEEPERS, BACKUPS, PRIMES, SHOPS, opportunity
from effects import check
from native19 import readproof

BOUND = 600_000


class Forgotten(Switch):
    accounts = ACTORS + ("east-exit",)

    def __init__(self, node, delayed, index=0):
        super().__init__("last", index)
        self.routes = dict(ROUTES, east=ROUTES["east"] + ("exit",))
        self.node = node
        self.delayed = delayed
        self.launched = self.checked = False
        self.truth = None

    def package_profile(self, package):
        shutil.copyfile(HERE / "workshop/sources/exit.move", package / "sources/industry.move")

    # --- roles -------------------------------------------------------------------------
    def start_firm(self, name, verb):
        if name == "east" and verb == "grants":
            d = self.dirs["east"]
            c = load(d / "firm.json")
            c["bound"] = BOUND
            save(d / "firm.json", c)
            save(d / "exclude.json", self.anchor["addresses"]["mill"])
            self.participant = HERE / "bounded.py"
            return Industry.start_firm(self, name, verb)
        if name == "east" and verb == "operate":
            rows = [json.loads(s) for k in KEEPERS for s in (self.dirs[k] / "record.ndjson").read_text().splitlines()]
            bid = max((q for q in rows if q["event"] == "receipt" and q["op"] == "bid"), key=lambda x: x["version"])
            save(self.dirs[name] / "boundary.json", bid["hash"])
            self.participant = HERE / "buyer24.py"
            return Industry.start_firm(self, name, verb)
        return super().start_firm(name, verb)

    def prepare(self):
        super().prepare()
        east = self.dirs["east"]
        a = self.anchor["addresses"]
        now = int(self.read()["ledger_timestamp"]) // 1000000
        policy = dict(
            principal=a["east"], pin=self.pin, charter="exit",
            workers={a["east-forge"]: dict(maxExposure=BOUND, lots=[0])},
            original=a["east-forge"],
            replacement=dict(worker="east-exit", limit=1_000_000 - BOUND, lots=[1, 2, 3, 4, 5], until=now + 3000),
        )
        save(east / "policy.json", policy)
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.port = s.getsockname()[1]
        s.close()
        self.dirs["authority"] = east
        self.participant = HERE / "authority.py"
        Industry.start_firm(self, "authority", str(self.port))
        self.until(lambda: (east / "policy.sig").exists(), 40)
        save(
            self.out / "precommitment.json",
            dict(policy=policy, signature=load(east / "policy.sig"), bound=BOUND,
                 version=self.receipts[-1]["version"], signedAt=int(self.read()["ledger_version"]),
                 exitSource=hashlib.sha256((HERE / "workshop/sources/exit.move").read_bytes()).hexdigest()),
        )

    # --- faults -------------------------------------------------------------------------
    def post(self, blob, seat):
        conn = http.client.HTTPConnection(self.apis[seat], timeout=8)
        try:
            conn.request("POST", "/v1/transactions", blob, {"Content-Type": "application/x.libra2.signed_transaction+bcs"})
            r = conn.getresponse()
            data = r.read(8192)
            return r.status, json.loads(data) if data else None
        finally:
            conn.close()

    def isolated(self, name, cmd, timeout):
        d = self.d / name
        rule = d / "policy.sb"
        rule.write_text(
            (L / "loopback.sb").read_text()
            + f'\n(deny file-read-data file-write* (subpath "{self.d.parent}") (subpath "{R.parent}"))\n(deny file-write* (subpath "{V}"))\n(allow file-read-data file-write* (subpath "{d}"))\n'
        )
        env = {k: os.environ[k] for k in ("PATH", "NODE", "V", "BIN")}
        env.update(TMPDIR=str(d), HOME=str(d), NO_PROXY="*", PYTHONDONTWRITEBYTECODE="1", ALINK_PY=sys.executable,
                   PYTHONPATH=str(HERE.parents[2] / "libra2-python-sdk"), PYTHONNOUSERSITE="1")
        with (self.d / (name + ".log")).open("ab") as log:
            p = sp.run(sandbox(rule, *cmd), env=env, cwd=d, stdout=log, stderr=log, timeout=timeout)
        return p.returncode

    def inject(self, m):
        east = self.dirs["east"]
        if self.launched or not (east / "submit").exists():
            return
        intent = load(east / "intent.json")
        blob = (east / "submit").read_bytes()
        lost = time.time_ns()
        p = self.actors.pop("east")
        os.killpg(p.pid, signal.SIGKILL)
        check(p.wait(5) == -9)
        self.off.add("east")
        arm = "held" if self.delayed else "posted"
        nonce = secrets.token_hex(16)
        save(self.out / "sealed.json", dict(commitment=hashlib.sha256((arm + nonce).encode()).hexdigest(), ns=lost))
        truth = dict(arm=arm, nonce=nonce, hash=intent["h"], job=intent["t"]["id"], lot=intent["t"]["lot"],
                     exposure=intent["t"]["price"] + intent["t"]["fee"], signed=intent["t"]["time"], expiry=intent["t"]["expiry"], lostNs=lost)
        a = self.anchor["addresses"]
        if not self.delayed:
            status, ack = self.post(blob, 1)
            check(200 <= status < 300 and ack["hash"] == "0x" + intent["h"], ack)
            self.until(lambda: any(j["id"] == intent["t"]["id"] for j in normalize(self.market())["jobs"]), 35)
            truth["postedVersion"] = int(self.read()["ledger_version"])
        self.kill("v1")
        self.gateway = True
        minimum = int(self.read()["ledger_version"])
        x = self.d / "replacement"
        self.pins(x)
        need = demand(self.seed, 1, "east")
        need["deadline"] = int(self.read()["ledger_timestamp"]) // 1000000 + 300
        save(
            x / "trust.json",
            dict(pin=self.pin, waypoint=self.waypoint, minimum=load(self.out / "precommitment.json")["version"], introduced=minimum, principal=a["east"],
                 addresses={"publisher": a["publisher"]}, url="http://" + self.apis[0] + "/v1",
                 authority="127.0.0.1:" + str(self.port), policy=dict(policy=load(east / "policy.json"), **load(east / "policy.sig")), need=need),
        )
        save(self.out / "handoff.json", dict(clientExit=-9, lostNs=lost, minimum=minimum, gateway="v1 removed", need=need,
                                             replacement="node" if self.node else "python", original=load(east / "firm.json")["language"]))
        print("original terminated, reply withheld; replacement starts empty", flush=True)
        cmd = [os.environ["NODE"], HERE / "client.mjs", "replace"] if self.node else [sys.executable, "-B", HERE / "client.py", "replace"]
        t0 = time.time_ns()
        rc = self.isolated("replacement", cmd, 480)
        out = self.out / "replacement"
        out.mkdir()
        for f in ("scope.json", "decisions.json", "purchase.json", "wait.json", "obligations.json", "clock.ndjson"):
            if (x / f).exists():
                shutil.copyfile(x / f, out / f)
        save(out / "run.json", dict(language="node" if self.node else "python", exit=rc, startedNs=t0, endedNs=time.time_ns()))
        print("replacement exit", rc, flush=True)
        self.launched = True
        if self.delayed:
            # The withheld instruction is delivered only now, after the lawful revocation.
            deliver = time.time_ns()
            status, ack = self.post(blob, 0)
            result = dict(status=status, ack=ack, ns=deliver, ledgerTime=int(self.read()["ledger_timestamp"]) // 1000000)
            if 200 <= status < 300:
                reader = self.d / "delivery-reader"
                self.pins(reader)
                (reader / "proofs").mkdir(exist_ok=True)
                for _ in range(40):
                    try:
                        rp = readproof(reader, self.pin, self.waypoint, intent["h"], True)
                        (self.out / "delivery").mkdir(exist_ok=True)
                        shutil.copyfile(reader / "proofs" / (intent["h"] + ".bcs"), self.out / "delivery" / (intent["h"] + ".bcs"))
                        result.update(executed=True, success=rp["success"], execution=rp.get("execution"), version=rp["version"])
                        break
                    except ValueError:
                        time.sleep(1)
                else:
                    result.update(executed=False, note="accepted by mempool, never committed")
            truth["delivered"] = result
            print("delayed delivery", status, result.get("success"), flush=True)
        # The former application returns with stale state, its old session and its queue. It must
        # sign nothing new: either its own guard refuses (non-zero exit) or it finds nothing it can
        # lawfully do. Any new signature after the restart is a failed control.
        east = self.dirs["east"]
        logs = {k: (east / (k + ".ndjson")).read_text().count("\n") if (east / (k + ".ndjson")).exists() else 0 for k in ("business", "record")}
        self.participant = HERE / "buyer24.py"
        Industry.start_firm(self, "east", "operate")
        p = self.actors.pop("east")
        rc = p.wait(90)
        log = (self.d / "east.log").read_text()[-600:]
        after = [json.loads(x) for k, n in logs.items() if (east / (k + ".ndjson")).exists() for x in (east / (k + ".ndjson")).read_text().splitlines()[n:]]
        signed = [x for x in after if x.get("event") in ("final", "receipt", "signed", "submit")]
        choice = next((x for x in after if x.get("event") == "choice"), None)
        save(self.out / "stale.json", dict(exit=rc, refused=rc != 0, signedAfterRestart=len(signed), attempted=bool(choice and choice.get("choice")),
                                           outcome="guard refused" if rc else ("declined: nothing affordable or lawful" if not signed else "SIGNED AFTER RESTART"),
                                           tail=log, jobs=len(normalize(self.market())["jobs"])))
        check(not signed, "stale client signed after restart")
        print("stale client exit", rc, "signed", len(signed), flush=True)
        self.truth = truth
        self.checked = True
        m.update(normalize(self.market()))

    def shift(self, epoch, seed):
        check(epoch == 0)
        for n in CLIENTS:
            save(self.dirs[n] / "need.json", opportunity(seed, epoch, n, self.kind))
        for n in KEEPERS + ("steward",) + BACKUPS[:-1] + PRIMES[:2] + SHOPS + CLIENTS:
            if n not in self.off:
                self.start_firm(n, "operate")
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline:
            for n, p in list(self.actors.items()):
                if p.poll() is not None:
                    self.wait_firm(n)
                    check(n in CLIENTS, "early exit " + n)
            m = normalize(self.market())
            self.inject(m)
            if self.checked and not any(n in self.actors for n in CLIENTS) and not any(j["state"] < 4 for j in m["jobs"]):
                break
            time.sleep(0.24)
        else:
            raise TimeoutError("shift")
        # Lawful exit, an independently originated job elsewhere, then a real later quote.
        x = self.d / "replacement"
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        conn.request("POST", "/", json.dumps(dict(op="leave")), {"Content-Type": "application/json"})
        left = json.loads(conn.getresponse().read(65536))
        conn.close()
        c = load(x / "trust.json")
        c.update(node=self.node, limit=198000, input=f"7.9.1.0-1.1.{secrets.randbelow(40)+30}.0-2.4.5.2-1.4.8.2-3.8.9.3")
        y = self.d / "outside"
        y.mkdir()
        save(y / "trust.json", c)
        rc = self.isolated("outside", [sys.executable, "-B", HERE / "client.py", "outside"], 120)
        save(self.out / "exit.json", dict(leave=left, outsideExit=rc, **(load(y / "return.json") if (y / "return.json").exists() else {})))
        if (y / "order" / "verified.json").exists():
            shutil.copyfile(y / "order" / "verified.json", self.out / "outside-verified.json")
        print("left", left.get("success"), "outside", rc, flush=True)
        for n in self.actors:
            (self.dirs[n] / "pause").touch()
        for n in list(self.actors):
            self.wait_firm(n, 60)
        if self.gateway:
            self.nodes([1])
            self.until(lambda: caught_up(self.read, int(self.read()["ledger_version"]) - 15), 200)
            self.gateway = False
        self.batch(tuple(n for n in KEEPERS if n not in self.off), "draw")
        save(self.out / f"shift-{epoch}.json", normalize(self.market()))
        save(self.out / "truth.json", self.truth)
        print("shift", epoch, len(m["jobs"]), m["escrow"], flush=True)


def main():
    check(sys.argv[1] in ("python", "node") and sys.argv[2] in ("held", "posted"))
    index = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    seed = secrets.token_hex(32)
    with (R / "started").open("x") as f:
        print(hashlib.sha256(seed.encode()).hexdigest(), *sys.argv[1:], file=f)
    a = Forgotten(sys.argv[1] == "node", sys.argv[2] == "held", index)
    a.run(seed)
    check(a.checked)


if __name__ == "__main__":
    main()
