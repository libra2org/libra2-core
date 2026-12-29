"""Disposable local operators. The test driver owns process lifetimes, never keys."""

import os, json, sys, subprocess as sp, time, shutil, select, concurrent.futures as cf
from pathlib import Path
from account import ROLE, load, digest, initial, replay, verify, audit

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "factory"))
import lab
from wire import put
from lab import V, L, R, BIN, sandbox

EXE = BIN / "enterprise"
lab.EXE = EXE
PY = Path(os.environ["PY"])


def now():
    return time.time_ns() // 1000


def mono():
    return time.monotonic_ns() / 1e6


def inspect(folder):
    assert folder.parent.resolve() == R.resolve() and not folder.is_symlink()
    cfg = load(folder / "deployment.json")
    if cfg["anchor"]["chain"] == 4:
        d = V / "private" / folder.name
        result = sp.run(
            sandbox(L / "offline.sb", EXE, "audit", d, cfg["anchor"]["waypoint"]),
            capture_output=True,
            timeout=300,
        )
        if result.returncode:
            raise RuntimeError(result.stderr.decode()[-580:])
        rows = [json.loads(x) for x in result.stdout.splitlines() if x.startswith(b"{")]
        assert len(rows) == 8
        p = folder / "proof.json"
        if p.exists():
            assert load(p) == rows
        else:
            put(p, rows)
    return audit(folder)


class Cell(lab.Lab):
    def __init__(self, label, kind="native"):
        super().__init__("e-" + label)
        self.kind = kind
        self.native = kind == "native"
        self.history = []
        self.timings = []
        self.pool = cf.ThreadPoolExecutor(8)
        self.peers = [
            "owner0",
            "owner1",
            "owner2",
            "plant",
            "consumer",
            "issuer",
            "clock",
            "custody",
            "owner3",
            "owner4",
        ]
        self.replicas = (
            ["replica" + str(i) for i in range(3)] if kind == "replicated" else []
        )
        self.started = mono()

    def create(self, role):
        d = self.d / role
        d.mkdir()
        if role not in ("planner", "replacement"):
            sp.run(sandbox(L / "offline.sb", EXE, "keys", d), check=True)
            shutil.copyfile(
                d / "public.json", self.d / (role.replace("owner", "agent") + ".json")
            )

    def worker(self, role):
        d = self.d / role
        if not d.exists():
            self.create(role)
        for f in ("deployment.json", "pin.json"):
            if not (d / f).exists():
                shutil.copyfile(self.d / f, d / f)
        rule = '(version 1)\n(allow default)\n(deny network*)\n(deny file-read-data file-write* (subpath "/Users"))\n'
        for root in [HERE, EXE, PY.parent.parent, self.mail]:
            assert (
                '"' not in str(root)
                and "\n" not in str(root)
                and not self.d.resolve().is_relative_to(root.resolve())
            )
            rule += f'(allow file-read-data (subpath "{root}"))\n'
        rule += f'(allow file-read-data file-write* (subpath "{d}"))\n'
        if self.native:
            for addr in (self.cfg["api"], self.cfg["backup"]):
                rule += f'(allow network* (local ip "localhost:*") (remote ip "localhost:{addr.split(":")[-1]}"))\n'
        f = self.d / (role + ".sb")
        f.write_text(rule)
        other = "owner1" if role == "owner0" else "owner0"
        assert (
            sp.run(
                sandbox(f, "/bin/cat", self.d / other / "keys"), capture_output=True
            ).returncode
            != 0
        )
        with open(self.d / (role + ".log"), "ab") as err:
            p = sp.Popen(
                sandbox(f, PY, "-B", HERE / "principal.py", role),
                stdin=sp.PIPE,
                stdout=sp.PIPE,
                stderr=err,
                cwd=d,
                env={
                    "PATH": "/usr/bin:/bin:/opt/homebrew/bin",
                    "BIN": str(BIN),
                    "HOME": str(d),
                    "PYTHONNOUSERSITE": "1",
                    "TOKIO_WORKER_THREADS": "2",
                    "RAYON_NUM_THREADS": "2",
                    "LIBRA2_DISABLE_TELEMETRY": "1",
                    "APTOS_DISABLE_TELEMETRY": "1",
                },
                start_new_session=True,
            )
        self.children[role] = p
        self.log("started", process=role)

    def batch(self, request, recipients):
        # On a refusal, drain every in-flight pipe before the next round.
        # Executor.map can raise on the first future while another is reading.
        pending = [self.pool.submit(request, role) for role in recipients]
        cf.wait(pending)
        return [result.result() for result in pending]

    def call(self, role, *a):
        # Retry the same bytes on a refused loopback connection. A transport
        # failure never authorizes a new effect, deadline or fault penalty.
        for delay in (0.15, 0.35, 0.7, 0):
            try:
                return self.exchange(role, *a)
            except ValueError as error:
                if (
                    not delay
                    or not self.native
                    or "Connection refused" not in str(error)
                ):
                    raise
                time.sleep(delay)

    def exchange(self, role, *a):
        if self.active.with_suffix(".stop").exists():
            raise InterruptedError("operator shutdown")
        child = self.children[role]
        try:
            child.stdin.write(json.dumps(a, separators=(",", ":")).encode() + b"\n")
            child.stdin.flush()
            if not select.select([child.stdout], [], [], 35)[0]:
                raise TimeoutError(role)
            result = child.stdout.readline()
            if not result:
                raise BrokenPipeError()
        except BrokenPipeError:
            raise RuntimeError(
                role + " exited " + (self.d / (role + ".log")).read_text()[-600:]
            )
        ok, value = json.loads(result)
        if not ok:
            raise ValueError(role + ": " + str(value))
        return value

    def setup(self):
        self.mail.mkdir(exist_ok=True)
        for name in self.peers + self.replicas:
            self.create(name)

        def pubkey(name, n=0):
            return bytes(load(self.d / name / "public.json")["roles"][n]).hex()

        add = [pubkey(k) for k in ("clock", "custody", "owner3")] + [
            pubkey("owner3", 1),
            pubkey("owner4"),
            pubkey("owner4", 1),
        ]
        if self.native:
            sp.run(sandbox(L / "loopback.sb", EXE, "setup", self.d), check=True)
            self.cfg = load(self.d / "deployment.json")
            self.apis = load(self.d / "api.json")
            self.nodes()
            self.until(lambda: self.synced(0))
        else:
            # Independent software enrollment for a conventional ledger, no BFT claim.
            pub = lambda r: load(self.d / r / "public.json")
            founders = [pub(r) for r in self.peers[:3]]
            founders[0]["roles"][1] = pub("plant")["roles"][0]
            charter = dict(
                founders=founders,
                nonce=list(digest("admission", add)),
                issuer=pub("issuer")["roles"][0],
                gate=pub("consumer")["roles"][0],
                replicas=[pub(r)["roles"][0] for r in self.replicas],
                unique=os.urandom(16).hex(),
            )
            anchor = dict(
                chain=0, mechanism=self.kind, charter=list(digest("charter", charter))
            )
            self.cfg = dict(anchor=anchor, charter=charter)
            put(self.d / "deployment.json", self.cfg)
            put(self.d / "pin.json", digest("deployment", anchor).hex())
        self.net = load(self.d / "pin.json")
        for f in ["deployment.json", "pin.json"]:
            shutil.copyfile(self.d / f, self.out / f)
        for role in self.peers + self.replicas + ["planner"]:
            self.worker(role)
        self.b = initial(self.cfg)
        if self.native:

            def ready():
                try:
                    return self.call("owner0", "observe") == self.b
                except ValueError as exc:
                    if "Error:" not in str(exc):
                        raise
                    time.sleep(0.25)
                    return False

            self.until(ready, 115)

        self.bundles = {}
        self.tx("propose", extra=json.dumps(add, separators=(",", ":")))
        self.tx("negotiate")
        self.log("active", mechanism=self.kind)

    def rejoin(self, role):
        self.worker(role)
        if not self.native:
            n = self.call(role, "observe")["rev"]
            for e in self.history[n:]:
                self.call(role, "commit", e["packet"], e["time_us"], e["book"])

    def submit(self, pkt):
        b = self.b
        n = b["rev"] + 1
        name = "owner" + str(pkt[2])
        stamp = now()
        if self.native:
            for k in range(5):
                try:
                    hint = self.call(name, "submit", pkt, n)
                    break
                except ValueError as exc:
                    if k == 4 or "Error:" not in str(exc):
                        raise
                    time.sleep(0.16)
            put(self.mail / f"tx-{n}.json", hint)
            self.log("outbox", revision=n, payer=name, hash=hint[1])
            return
        tmp = self.d / "conventional"
        tmp.mkdir(exist_ok=True)
        put(tmp / "check.json", [b, pkt, stamp])
        p = sp.run(
            sandbox(L / "offline.sb", EXE, "check", tmp),
            capture_output=True,
            timeout=10,
        )
        if p.returncode:
            raise RuntimeError(p.stderr.decode()[-275:])
        after = json.loads(p.stdout.splitlines()[-1])
        signers = [r for r in self.replicas if r in self.children]
        if self.replicas:
            assert len(signers) >= 2

        def apply(r):
            return self.call(r, "commit", pkt, stamp, after)

        attestations = {}
        if signers:
            for r in signers:
                for event in self.history[self.call(r, "observe")["rev"] :]:
                    self.call(
                        r, "commit", event["packet"], event["time_us"], event["book"]
                    )
            for r, sig in zip(signers, self.batch(apply, signers)):
                key = bytes(self.cfg["charter"]["replicas"][int(r[-1])]).hex()
                verify(key, "replica", [self.net, n, pkt], sig)
                attestations[r] = sig
        recipients = [
            r for r in self.peers + ["replacement", "planner"] if r in self.children
        ]
        assert all(self.batch(apply, recipients))
        event = dict(
            version=n,
            revision=n,
            hash=digest("packet", pkt).hex(),
            packet=pkt,
            time_us=stamp,
            book=after,
            cash=after["cash"],
            escrow=after["escrow"],
            replicas=attestations,
        )
        self.history.append(event)
        self.b = after

    def settle(self, pkt):
        b = self.b
        n = b["rev"] + 1
        who = "owner" + str(pkt[2])
        deadline = time.monotonic() + 80
        retry = time.monotonic() + 2
        count = 0
        message = "pending"
        while time.monotonic() < deadline:
            try:
                nxt = self.call(who, "observe")
                if nxt["rev"] == n:
                    assert nxt == replay(b, pkt, pkt[0][1] - 90000000, self.net)
                    self.b = nxt
                    return
            except ValueError as exc:
                message = str(exc)
            if time.monotonic() >= retry and count < 8:
                count += 1
                retry = time.monotonic() + 2
                try:
                    self.call(who, "relay", n)
                except ValueError as exc:
                    message = str(exc)
                    self.log(
                        "relay_error", revision=n, number=count, reason=message[:180]
                    )
                else:
                    self.log("rebroadcast", revision=n, number=count)
            time.sleep(0.08)
        raise RuntimeError("finality " + str(n) + " " + message)

    def vote(self, orders, price=12, fee=6, risk=8):
        results = self.batch(
            lambda role: self.call(role, "evaluate", orders, price, fee, risk, 40),
            ["owner1", "issuer", "clock"],
        )
        for key, (vote, sig) in zip([1, 7, 8], results):
            verify(self.b["keys"][key], "vote", vote, sig)
        self.log("ballot", votes=results)
        return all(v["choice"] == "accept" for v, _ in results)

    def form(self):
        ads = {}
        for name in self.peers:
            ad, sig = self.call(name, "advertise")
            verify(self.b["keys"][ad["principal"]], "ad", [self.net, ad], sig)
            ads[name] = [ad, sig]
        self.log("discovery", offers=ads)
        # Short horizon fails the independent members' outside options.
        assert not self.vote(1, 10, 7)
        if not self.vote(4, 10, 7):
            assert self.vote(4, 12, 6)
        quotes = [
            dict(name=n, quote=6 + ad["ask"], risk=ad["bond"], viable=True)
            for n, (ad, sig) in ads.items()
            if ad["service"] == "layout"
        ]
        assert len(quotes) == 2
        local = self.call("owner0", "decide", quotes, 7)
        choice = self.call("owner0", "decide", quotes, 16)
        self.log("competition", quotes=quotes, short=local, recurring=choice)
        assert local == "direct" and choice in ("owner2", "owner3")
        self.preferred = int(choice[-1])
        for op in ("ratify", "admit", "activate"):
            self.tx(op)

    def bid(self, t, transfer=False):
        supplier = 3 if transfer else t[3]
        role = "owner" + str(supplier)
        for amount in [5, t[2]]:
            bid, sig = self.call(role, "bid", t[0], amount)
            verify(self.b["keys"][10 if supplier == 3 else 2], "bid", bid, sig)
            assert bid[:5] == [self.net, self.b["rev"], t[0], supplier, amount]
            self.log("bid", terms=bid, signature=sig)
            if bid[-1] == "accept":
                return True
            if bid[-1] == "refuse":
                return False
        return False

    def sign(self, op, terms=(), extra=""):
        b = self.b
        cmd = [
            self.net,
            now() + 90000000,
            b["generation"],
            b["rev"],
            op,
            list(terms),
            extra,
            b["charter"],
        ]
        ids = replay(b, [cmd, [], 0], now(), self.net, True)

        def approve(k):
            for attempt in range(5):
                try:
                    return self.call(ROLE[k], "consent", cmd)
                except ValueError as e:
                    if attempt == 4 or "Error:" not in str(e):
                        raise
                    time.sleep(0.15)

        signatures = self.batch(approve, ids)
        return [cmd, signatures, 0]

    def tx(self, op, terms=(), extra=""):
        start = mono()
        if op in ("reserve", "authorize", "transfer"):
            for t in terms:
                assert self.bid(t, op == "transfer")
        pkt = self.sign(op, terms, extra)
        approved = mono()
        self.submit(pkt)
        sent = mono()
        if self.native:
            self.settle(pkt)
        end = mono()
        self.timings.append(
            dict(
                stage=op,
                revision=self.b["rev"],
                signatures=len(pkt[1]),
                approval_ms=approved - start,
                submit_ms=sent - approved,
                finality_ms=end - sent,
                escrow=self.b["escrow"],
                load=os.getloadavg()[0],
                end=end,
            )
        )
        self.log(
            "final",
            revision=self.b["rev"],
            op=op,
            cash=self.b["cash"],
            escrow=self.b["escrow"],
            phase=self.b["phase"],
        )
        return pkt

    def make(self, t, restart=False):
        i = t[0]
        spec = self.call("owner1", "produce", t, None)
        layout = self.call("owner" + str(t[3]), "produce", t, spec)
        best = self.call("owner0", "produce", t, layout)
        artifact = self.call("clock", "produce", t, best)
        results = self.batch(
            lambda r: self.call(r, "produce", t, artifact),
            ["issuer", "custody", "plant"],
        )
        assert results[0] == results[1] == results[2]
        use, sig = self.call("consumer", "produce", t, artifact)
        if restart:
            self.kill("consumer")
            self.rejoin("consumer")
            assert self.call("consumer", "produce", t, artifact) == [use, sig]
            self.log("consumer restarted", order=i)
        self.bundles[str(i)] = dict(
            request=spec,
            candidate=layout,
            artifact=artifact,
            quality=results[0],
            consumption=use,
            signature=sig,
        )
        put(self.out / "receipts.json", self.bundles)
        return results[0]["artifact_hash"]

    def replace(self):
        for role in ["planner", "owner2", "owner4"]:
            self.kill(role)
        self.rejoin("replacement")
        row = self.call("replacement", "reconstruct")
        assert row["rev"] == self.b["rev"] and row["cash"] == self.b["cash"]
        self.log("recovered", snapshot=row)
        return row["obligations"]

    def finish(self):
        put(self.out / "times.json", self.timings)
        put(self.out / "receipts.json", self.bundles)
        if self.native:
            self.until(lambda: self.synced(self.b["rev"]))
        else:
            put(
                self.out / "proof.json",
                [dict(events=self.history, terminal=self.b, anchor=self.cfg["anchor"])],
            )
        self.close()
        assert inspect(self.out) == self.b
        self.log(
            "audited",
            revision=self.b["rev"],
            cash=self.b["cash"],
            escrow=self.b["escrow"],
        )
        print(self.name, self.b["phase"], self.b["cash"], self.b["escrow"], flush=True)

    def close(self):
        self.pool.shutdown(wait=True)
        super().close()
