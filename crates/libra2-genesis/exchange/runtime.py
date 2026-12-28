"""Disposable local operators. The test driver owns process lifetimes, never keys."""

import os, json, sys, subprocess as sp, time, signal, shutil, hashlib, select, concurrent.futures as cf
from pathlib import Path
from check import FACTS, load, digest, initial, replay, verify, audit

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "factory"))
import lab
from wire import put
from lab import V, L, R, BIN, sandbox

EXE = BIN / "exchange"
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
        super().__init__("x-" + label)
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
        if self.native and role != "planner":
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
                sandbox(f, PY, "-B", HERE / "worker.py", role),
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

    def setup(self, mode="fixture"):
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
        self.batch(lambda x: self.call(x, "provision"), ["plant", "custody"])
        self.tx("open", extra=mode + "/" + json.dumps(add, separators=(",", ":")))
        if mode == "live":
            self.tx("admit")
        self.log("active", mechanism=self.kind)

    def stop_worker(self, name):
        self.kill(name)

    def replace(self, stale=None):
        if "planner" in self.children:
            self.stop_worker("planner")
        if "replacement" in self.children:
            self.stop_worker("replacement")
        if (self.d / "replacement").exists():
            (self.d / "replacement").rename(self.d / ("archive-" + str(time.time_ns())))
        self.worker("replacement")
        if not self.native:
            for e in self.history:
                self.call("replacement", "commit", e["packet"], e["time_us"], e["book"])
        revision, rows = self.call("replacement", "recover", stale)
        assert revision == self.b["rev"]
        self.log(
            "reconstructed",
            revision=revision,
            obligations=rows,
            stale_ignored=stale is not None,
        )
        return rows

    parallel = True

    def queue(self, steps, rows, attempt=1, roles=("plant", "custody")):
        start = mono()
        actions = steps.split()
        data = self.batch(
            lambda n: self.call(n, "queue", actions, rows, attempt), roles
        )
        self.log(
            "queue",
            attempt=attempt,
            actions=actions,
            roles=roles,
            orders=[t[0] for t in rows],
            duration=mono() - start,
            revision=self.b["rev"],
            phases=[s["phase"] for s in data[0][-1]],
        )
        return data

    def record(self, op, terms):
        return self.batch(
            lambda n: self.call(n, "record", op, terms), ["plant", "custody"]
        )

    def proof(self, op, terms):
        evidence = self.batch(
            lambda n: self.call(n, "read", op, terms), ["plant", "custody"]
        )
        assert evidence[0][0] == evidence[1][0] and evidence[0][0][3] == terms
        return json.dumps(evidence[0][0][-1], separators=(",", ":")), [
            r[1] for r in evidence
        ]

    def sign(self, op, terms, extra=""):
        b = self.b
        receipts = []
        if op in FACTS:
            extra, receipts = self.proof(op, terms)
        if op == "tick" and not extra:
            extra = "1"
        cmd = [
            self.net,
            now() + 90000000,
            b["generation"],
            b["tick"],
            op,
            terms,
            extra,
            b["rev"],
        ]
        ids = replay(
            b,
            [cmd, [], next(i for i in range(3) if not b["revoked"][i])],
            now(),
            self.net,
            preview=True,
        )
        lookup = self.peers[:3] + [
            "plant",
            "owner1",
            "owner2",
            "consumer",
            "issuer",
            "clock",
            "custody",
            "owner3",
            "owner3",
            "owner4",
            "owner4",
        ]
        owners = list(dict.fromkeys(lookup[i] for i in ids))

        def request(n, provider=None):
            for i in range(5):
                try:
                    return self.call(n, "consent", cmd, b["rev"], provider)
                except ValueError as exc:
                    if (
                        i == 4
                        or not self.native
                        or not any(
                            x in str(exc)
                            for x in [
                                "pending",
                                "timeout",
                                "not found",
                                "epoch",
                                "transaction",
                                "Error:",
                                "temporarily",
                            ]
                        )
                    ):
                        raise
                    time.sleep(0.12)

        proofs = (
            self.batch(request, owners) if self.parallel else list(map(request, owners))
        )
        by_role = dict(zip(owners, proofs))
        ordered = [by_role[lookup[i]].pop(0) for i in ids]
        if op == "rotate":
            ordered.append(by_role["owner" + extra[0]].pop())
        return cmd, ordered + receipts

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
        recipients = [r for r in self.peers + ["replacement"] if r in self.children]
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

    def tx(self, op, terms=None, extra="", payer=None):
        if payer is None:
            payer = next(
                i
                for i in range(3)
                if "owner" + str(i) in self.children and not self.b["revoked"][i]
            )
        start = mono()
        cmd, sigs = self.sign(op, terms or [], extra)
        approved = mono()
        pkt = [cmd, sigs, payer]
        self.submit(pkt)
        sent = mono()
        if self.native:
            self.settle(pkt)
        end = mono()
        self.timings.append(
            dict(
                stage=op,
                revision=self.b["rev"],
                approval_ms=approved - start,
                submit_ms=sent - approved,
                finality_ms=end - sent,
                settle_ms=end - approved,
                escrow=self.b["escrow"],
                load=os.getloadavg()[0],
                end=end,
            )
        )
        self.log(
            "final",
            revision=self.b["rev"],
            op=op,
            amount=self.b["escrow"],
            tick=self.b["tick"],
        )
        if op in ("commission", "cut"):
            self.queue("admit", terms)
        if op in ("handoff", "rescue"):
            issued = [t for t in terms if t[9] and self.b["tick"] < t[5] + 5]
            if issued:
                self.queue("admit", issued, 2)
        return self.b

    def finish(self):
        for k in ["consumer", "plant", "custody"]:
            put(self.out / (k + ".json"), self.call(k, "receipts"))
        for role in ("plant", "custody"):
            history, sig = self.call(role, "history")
            put(self.out / (role + "-queue.json"), history)
            put(self.out / (role + "-queue.sig.json"), sig)
            put(self.out / (role + "-journal.json"), self.call(role, "journal"))
        put(self.out / "times.json", self.timings)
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
            held=self.b["escrow"],
        )
        print(self.name, self.b["rev"], self.b["cash"], self.b["escrow"], flush=True)

    def close(self):
        self.pool.shutdown(wait=True)
        super().close()
