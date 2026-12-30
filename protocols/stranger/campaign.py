"""Native bootstrap and observer. Never chooses a bid or accesses a participant key."""

import concurrent.futures as cf
import json, os, secrets, shutil, signal, subprocess as sp, sys, time
from pathlib import Path
from channel import digest, load, require, save
from native19 import readproof, short
from drain import SettlementWindow

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE.parent / x) for x in ("institution", "exchange", "independent", "market")
]
from native import Lab, R, V, L, BIN, sandbox
from common import cmds
from replay import audit
from readiness import caught_up


class Trial(Lab):
    def __init__(self, kind, index):
        super().__init__()
        self.kind = kind
        self.index = index
        self.actors = {}
        self.dirs = {}
        self.langs = ["python", "rust", "typescript"]
        self.langs = self.langs[index % 3 :] + self.langs[: index % 3]
        self.started_at = time.monotonic()
        print(self.name, kind, index, flush=True)

    def wait(self, predicate, timeout=240):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            for name, proc in self.actors.items():
                if proc.poll() is not None:
                    raise RuntimeError((name, proc.returncode, self.d))
            if predicate():
                return
            time.sleep(0.4)
        raise TimeoutError(str(self.d))

    def launch(self, name, command):
        d = self.dirs[name]
        stranger = name == "outside"
        policy = d / "policy.sb"
        # Deny other economic homes. Only the external executable and introduction
        # enter the outside directory. The challenger cannot read the checkout.
        forbidden = [V / "private", R]
        if stranger:
            forbidden = [V, HERE.parents[2], Path(os.environ["HOME"])]
        denied = " ".join('(subpath "' + str(p) + '")' for p in forbidden)
        sandbox_text = (
            L / "loopback.sb"
        ).read_text() + f'\n(deny file-read-data file-write* {denied})\n(deny file-write* (subpath "{V}"))\n(allow file-read-data file-write* (subpath "{d}"))\n'
        # Optional local delivery of raw, untrusted native proof bytes.
        # Producers cannot read the entrant home. The entrant cannot write
        # to the shared spool. A receipt never conveys signing authority.
        witness = self.d / "receipts"
        share = os.getenv("ALINK_EXPORT_RECEIPTS") == "1" and name in (
            "outside",
            "client",
            "second",
        )
        if share:
            witness.mkdir(exist_ok=True)
            access = "file-read-data" if stranger else "file-read-data file-write*"
            sandbox_text += f'(allow {access} (subpath "{witness}"))\n'
        policy.write_text(sandbox_text)
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(d),
            "NO_PROXY": "*",
            "GOMAXPROCS": "2",
            "TMPDIR": str(d),
        }
        if share:
            env["ALINK_RECEIPT_DIR"] = str(witness)
        if not stranger:
            env.update({k: os.environ[k] for k in ("NODE", "PATH", "BIN", "HOME", "V")})
            env.update(
                PYTHONPATH=str(HERE.parents[2] / "libra2-python-sdk"),
                TOKIO_WORKER_THREADS="1",
                RAYON_NUM_THREADS="1",
                PYTHONNOUSERSITE="1",
            )
        with (self.d / (name + ".log")).open("ab") as log:
            self.actors[name] = sp.Popen(
                sandbox(policy, *command),
                cwd=d,
                env=env,
                stdout=log,
                stderr=sp.STDOUT,
                start_new_session=True,
            )
        self.log("started", actor=name, pid=self.actors[name].pid)

    def halt(self, name):
        p = self.actors.pop(name)
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
        p.wait(timeout=10)
        self.log("removed", actor=name, code=p.returncode)

    def prepare(self):
        self.setup()
        self.new("seed", fund=False)
        for n in ["publisher", "registry", "steward"]:
            self.new(n)
            self.dirs[n] = self.d / ("person-" + n)
        self.target = self.addr["publisher"] + "::lot"
        dest = self.d / "package.json"
        # Give simultaneous deployments separate compiler workspaces.
        package = self.d / "package"
        shutil.copytree(HERE / "workshop" / "sources", package / "sources")
        manifest = (
            (HERE / "workshop" / "Move.toml")
            .read_text()
            .replace("../../../libra2-move", str(HERE.parents[1] / "libra2-move"))
        )
        (package / "Move.toml").write_text(manifest)
        sp.run(
            sandbox(
                L / "offline.sb",
                BIN / "libra2",
                "move",
                "build-publish-payload",
                "--package-dir",
                package,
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
            timeout=900,
        )
        self.send(
            "publisher",
            "publish_package_txn",
            *[x["value"] for x in load(dest)["args"]],
        )
        (self.d / "owner0/keys").unlink()
        roles = {"north": "2", "south": "2"}
        if self.kind not in ("pilot", "pairings"):
            roles["outside"] = "3"
        roles["client"] = "1"
        if self.kind == "technical":
            roles["second"] = "1"
        if self.kind == "pairings":
            roles = dict(
                north="2", south="2", west="2", client="1", second="1", third="1"
            )
        invites = {n: secrets.token_hex(32) for n in roles}
        eligible = {digest(bytes.fromhex(invites[n])): r for n, r in roles.items()}
        charter = digest(
            [
                "workshop",
                self.pin,
                sorted(eligible.items()),
                12000000,
                3200000,
                240000,
                3500000,
            ]
        )
        base = dict(
            feeEndowment=3500000,
            pin=self.pin,
            charter=charter,
            waypoint=self.waypoint,
            publisher=short(self.addr["publisher"]),
            apis=["http://" + x + "/v1" for x in self.apis[:2]],
        )
        self.anchor = base
        if self.kind == "pilot":
            for _ in range(450):
                if b"stranger-proof" in (BIN / "agent-wallet").read_bytes():
                    break
                time.sleep(4)
        save(
            self.out / "anchor.json",
            dict(
                base,
                addresses=self.addr,
                kind=self.kind,
                index=self.index,
                revision=sp.check_output(
                    ["git", "rev-parse", "HEAD"], text=True
                ).strip(),
            ),
        )
        for n in ("publisher", "registry", "steward"):
            d = self.dirs[n]
            self.pins(d)
            save(
                d / "local.json",
                dict(
                    base,
                    type=n,
                    registrar=short(self.addr["registry"]),
                    steward=short(self.addr["steward"]),
                    eligibility=eligible if n == "registry" else {},
                    opening=12000000,
                    sdk=cmds()["python"],
                ),
            )
            self.launch(n, [sys.executable, "-B", HERE / "office.py"])
            if n == "publisher":
                require(self.actors.pop(n).wait(timeout=180) == 0, "form")
                require(not self.market()["members"])
                self.log("empty", version=self.read()["ledger_version"])
        endpoint = self.dirs["registry"] / "endpoint.json"
        self.wait(lambda: endpoint.exists())
        for i, (n, role) in enumerate(roles.items()):
            d = self.d / ("person-" + n)
            d.mkdir()
            self.dirs[n] = d
            intro = dict(
                load(endpoint),
                invite=invites[n],
                **{k: base[k] for k in ["pin", "charter", "waypoint"]},
            )
            if n == "outside":
                binary = Path(os.environ["STRANGER_CLIENT"])
                require(digest(binary.read_bytes()) == os.environ["STRANGER_SHA256"])
                shutil.copy2(binary, d / "participant")
                save(d / "intro.json", intro)
                self.launch(n, [d / "participant"])
            else:
                slot = {
                    "north": 0,
                    "south": 1,
                    "west": 2,
                    "client": 2,
                    "second": 0,
                    "third": 1,
                }[n]
                lang = self.langs[slot]
                self.pins(d)
                config = {**base, **intro}
                config.update(
                    type="member",
                    role=role,
                    sdk=cmds()[lang],
                    language=lang,
                    horizon=(
                        12
                        if self.kind == "commercial"
                        else 3 if self.kind in ("technical", "pairings") else 1
                    ),
                    pairings=self.kind == "pairings",
                    limit=650000,
                    shocks=self.kind == "commercial",
                    drill=self.kind == "technical",
                    cost=100000 + secrets.randbelow(160000),
                )
                save(d / "local.json", config)
                self.launch(n, [sys.executable, "-B", HERE / "member.py"])
            self.wait(lambda: (d / "public.json").is_file(), 240)
            rec = load(d / "public.json")
            self.addr[n] = "0x" + short(rec["address"])
            print("admitted", n, flush=True)

    def market(self):
        return self.read(
            0,
            "/accounts/"
            + self.addr["publisher"]
            + "/resource/"
            + self.target
            + "::Market",
        )["data"]

    def fault(self):
        def tips(n):
            return [int(self.read(i)["ledger_version"]) for i in range(n)]

        for seat in (6, 5, 4):
            self.kill("v" + str(seat))
        for _ in range(4):
            held = tips(4)
            time.sleep(13)
            if tips(4) == held:
                break
        else:
            raise RuntimeError("four advanced")
        start = time.monotonic()
        self.nodes([4])

        def moving():
            try:
                return min(tips(5)) > max(held) + 2
            except OSError:
                return False

        self.wait(moving, 240)
        save(
            self.out / "quorum.json",
            dict(four=held, five=tips(5), ms=int(1000 * (time.monotonic() - start))),
        )
        self.nodes([5, 6])

    def snapshot(self):
        (self.out / "proofs").mkdir()
        end = int(self.read()["ledger_version"])
        hashes = []
        import urllib.request

        for n in range(0, end + 1, 100):
            with urllib.request.urlopen(
                "http://"
                + self.apis[0]
                + "/v1/transactions?start="
                + str(n)
                + "&limit=100",
                timeout=90,
            ) as f:
                hashes.extend(
                    x["hash"]
                    for x in json.load(f)
                    if x["type"] == "user_transaction" and int(x["version"]) <= end
                )

        def fetch(h):
            # Retry only a transport failure on an existing transaction.
            # Never resubmit a purchase or treat invalid evidence as transient.
            for attempt in range(4):
                try:
                    x = readproof(self.out, self.pin, self.waypoint, h[2:], True)
                    break
                except ValueError as error:
                    if attempt == 3 or "error sending request" not in str(error):
                        raise
                    time.sleep(attempt + 1)
            return dict(
                hash=h,
                sender=x["payer"],
                **{
                    k: x[k]
                    for k in (
                        "sequence",
                        "version",
                        "args",
                        "function",
                        "gas",
                        "success",
                    )
                },
            )

        with cf.ThreadPoolExecutor(2) as pool:
            records = list(pool.map(fetch, hashes))
        save(
            self.out / "balances.json",
            {short(self.addr[k]): self.balance(k) for k in self.addr},
        )
        save(self.out / "final.json", self.market())
        return records

    def run(self):
        try:
            self.prepare()
            failures = self.kind == "technical"
            if failures:
                self.wait(
                    lambda: any(
                        int(x["state"]) in (1, 2) for x in self.market()["jobs"]
                    )
                )
                self.fault()
                self.halt("registry")

            def done():
                return all(
                    (self.dirs[n] / "complete.json").exists()
                    for n in self.dirs
                    if n in ("client", "second", "third")
                )

            self.wait(done, 1800)
            # Completion of the commissioned workloads does not mean that an
            # independent seller has finished spending its new credit.
            window = SettlementWindow()
            try:
                self.wait(
                    lambda: window.ready(
                        self.market()["jobs"], int(self.read()["ledger_timestamp"])
                    ),
                    300,
                )
            except TimeoutError:
                # Preserve the last authenticated state, including open claims.
                self.log("settlement_window_expired")
            for n in list(self.actors):
                self.halt(n)
            tip = int(self.read()["ledger_version"])
            self.until(lambda: caught_up(self.read, tip) and self.epoch() >= 3, 260)
            records = self.snapshot()
            for n, d in self.dirs.items():
                for f in ("record.ndjson", "public.json", "journal.ndjson"):
                    if (d / f).is_file():
                        shutil.copyfile(d / f, self.out / (n + "-" + f))
        finally:
            for n in list(self.actors):
                self.halt(n)
            self.close()
        self.consensus_trace()
        audit(self.out, records)
        from reconcile import reconstruct

        report = reconstruct(self.out)
        save(self.out / "audit.json", report)
        if self.kind == "pairings":
            from pairings import check_coverage

            save(self.out / "pairings.json", check_coverage(self.out, report))
        print(
            {k: report[k] for k in ("paid", "gas", "gross", "independent")}, flush=True
        )
        with (R / "campaigns").open("a") as f:
            f.write(self.name + "\n")
        require(
            report["escrow"] == 0 and window.complete,
            "settlement incomplete, inspect retained claims and replay",
        )


if __name__ == "__main__":
    require(
        sys.argv[1] in ["technical", "commercial", "pilot", "reproduce", "pairings"]
    )
    Trial(sys.argv[1], int(sys.argv[2])).run()
