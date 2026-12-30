"""Disposable bootstrap and failure observer. No post-bootstrap economic actions."""

from common import *
import random, socket, signal, shutil, concurrent.futures as cf

sys.path[:0] = [
    str(HERE.parent / x) for x in ("institution", "exchange", "independent")
]
from native import Lab, R, V, L, BIN, sandbox
from federation import issue
from replay import audit
from readiness import caught_up


class Trial(Lab):
    def prepare(self, index):
        self.setup()
        self.log(
            "load",
            average=os.getloadavg(),
            revision=sp.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        )
        self.new("seed", fund=False)
        self.new("publisher")
        self.target = self.addr["publisher"] + "::lot"
        for n in ROLES:
            self.new(n)
        dest = self.d / "package.json"
        sp.run(
            sandbox(
                L / "offline.sb",
                BIN / "libra2",
                "move",
                "build-publish-payload",
                "--package-dir",
                HERE / "market",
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
            timeout=500,
        )
        self.send(
            "publisher",
            "publish_package_txn",
            *[x["value"] for x in load(dest)["args"]],
        )
        # Retire only the disposable bootstrap signer. No further grants.
        (self.d / "owner0/keys").unlink()
        names = ["publisher"] + ROLES + ["coordinator"]
        group = issue(self.d / "channels", names, self.pin)
        sockets = []
        for n in names:
            host = socket.socket()
            host.bind(("127.0.0.1", 0))
            sockets.append(host)
            group["peers"][n].update(port=host.getsockname()[1], host="127.0.0.1")
        langs = {n: LANG[(i + index) % 3] for i, n in enumerate(ROLES)}
        langs.update(
            publisher="python",
            coordinator="python",
            director="rust",
            mill="rust",
            fab="python",
            forge="typescript",
            alpha="rust",
            beta="python",
            gamma="typescript",
        )
        rng = random.Random(17170 + index)
        series = [
            dict(n=1, buyer=1, batch=False, pair=-1),
            dict(n=2, buyer=1, batch=True, pair=0),
        ]
        for i, count in enumerate([1, 2, 4, 8, 16], 1):
            order = [False, True]
            rng.shuffle(order)
            for combined in order:
                series.append(
                    dict(n=count, buyer=1 + (i + index) % 3, batch=combined, pair=i)
                )
        if "MESH_PILOT" in os.environ:
            series = series[: int(os.environ["MESH_PILOT"])]
        rules = dict(
            pin=self.pin,
            addresses=self.addr,
            roles=ROLES,
            reserve=3200000,
            claim=240000,
            limit=1000000,
            series=series,
            peers=group["peers"],
            mandates={n: ops(n) for n in names[:-1]},
        )
        c = self.c = dict(
            pin=self.pin,
            addresses=self.addr,
            roles=ROLES,
            waypoint=self.waypoint,
            peers=group["peers"],
            charter=digest(rules),
            rules=rules,
            lang=langs,
            target=self.target,
            series=series,
            index=index,
            fields=FIELDS,
        )
        save(self.out / "config.json", c)
        for n in names:
            d = self.d / ("person-" + n)
            if n == "coordinator":
                d.mkdir()
            for f in (self.d / "channels" / n).iterdir():
                shutil.move(f, d / f.name)
            self.pins(d)
            save(
                d / "operator.json",
                dict(
                    c, name=n, profile="local", sdk=cmds()[langs[n]], api=self.apis[0]
                ),
            )
            save(
                d / "mandate.json",
                dict(
                    port=int(self.apis[0].split(":")[-1]),
                    pin=self.pin,
                    address=self.addr.get(n),
                    target=self.target,
                    ops=rules["mandates"].get(n, []),
                    units=(20000 if n == "publisher" else 4000),
                    floor=10000 if n == "director" else 100000,
                ),
            )
            (d / "export").mkdir()
        for s in sockets:
            s.close()
        self.log("endowment-closed", last=self.receipts[-1]["version"])
        for name in names[1:] + names[:1]:
            self.launch(name)

    def launch(self, n):
        d = self.d / ("person-" + n)
        policy = d / "run.sb"
        policy.write_text(
            (L / "loopback.sb").read_text()
            + f'\n(deny file-read-data file-write* (subpath "{V}/private") (subpath "{R}"))\n(deny file-write* (subpath "{V}"))\n(allow file-read-data file-write* (subpath "{d}"))\n'
        )
        with (self.d / (n + ".log")).open("ab") as f:
            env = {k: os.environ[k] for k in ("NODE", "BIN", "PATH", "HOME")}
            env.update(
                PYTHONPATH=str(ROOT / "libra2-python-sdk"),
                TOKIO_WORKER_THREADS="1",
                PYTHONNOUSERSITE="1",
                NO_PROXY="*",
                RAYON_NUM_THREADS="1",
            )
            self.actors[n] = sp.Popen(
                sandbox(policy, env["NODE"], HERE / "operator.mjs"),
                cwd=d,
                env=env,
                stdout=f,
                stderr=sp.STDOUT,
                start_new_session=True,
            )
        self.log("started", actor=n, pid=self.actors[n].pid)

    def stop(self, n, loss=False):
        p = self.actors.pop(n)
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
        p.wait(timeout=10)
        d = self.d / ("person-" + n)
        shutil.copytree(d / "export", self.out / "actors" / n)
        if loss:
            require(p.returncode == -9, n)
            shutil.rmtree(d)
        self.log("removed", actor=n, lost=loss, code=p.returncode)

    def watch(self, pred, timeout=1200):
        start = time.monotonic()
        tick = -1
        while time.monotonic() - start < timeout:
            for n, p in self.actors.items():
                if p.poll() not in (None, 0):
                    raise RuntimeError((n, (self.d / (n + ".log")).read_text()[-1200:]))
            try:
                m = self.read(
                    0,
                    "/accounts/"
                    + self.addr["publisher"]
                    + "/resource/"
                    + self.target
                    + "::Market",
                )["data"]
            except OSError:
                time.sleep(0.4)
                continue
            if tick != m["tick"]:
                tick = m["tick"]
                print(tick, m["cycle"], m["stage"], m["revision"], flush=True)
                self.log(
                    "state",
                    tick=int(tick),
                    cycle=int(m["cycle"]),
                    stage=int(m["stage"]),
                )
            if pred(m):
                return
            time.sleep(0.25)
        raise TimeoutError(tick)

    def snapshot(self):
        (self.out / "proofs").mkdir()
        ids = []
        end = int(self.read()["ledger_version"])
        for start in range(0, end + 1, 100):
            tx = self.read(0, "/transactions?start=" + str(start) + "&limit=100")
            ids.extend(x["hash"] for x in tx if x["type"] == "user_transaction")

        def get(h):
            v = proof(self.out, self.c, h, True)
            return dict(
                hash=h,
                sender=v["payer"],
                **{
                    k: v[k]
                    for k in [
                        "sequence",
                        "version",
                        "args",
                        "function",
                        "gas",
                        "success",
                    ]
                },
            )

        with cf.ThreadPoolExecutor(3) as pool:
            return sorted(pool.map(get, ids), key=lambda v: v["version"])

    def run(self, index):
        self.actors = {}
        try:
            self.prepare(index)
            self.watch(lambda m: int(m["cycle"]) == 1 and int(m["cut"]) == 1)
            for n in (
                "coordinator",
                "publisher",
                "planner",
                "assembler",
                "scheduler",
                "review",
            ):
                self.stop(n, True)
            for i in [6, 5, 4]:
                self.kill("v" + str(i))

            def progress(k):
                return [int(self.read(i)["ledger_version"]) for i in range(k)]

            for _ in range(5):
                held = progress(4)
                time.sleep(5.2)
                if held == progress(4):
                    break
            else:
                raise RuntimeError("four advanced")
            start = time.monotonic()
            self.nodes([4])

            def five():
                try:
                    return min(progress(5)) > max(held) + 3
                except OSError:
                    return False

            self.until(five, 220)
            save(
                self.out / "partition.json",
                dict(
                    four=held,
                    five=progress(5),
                    ms=round(1000 * (time.monotonic() - start)),
                ),
            )
            self.watch(lambda m: int(m["stage"]) == 12)
            time.sleep(2)
            self.log("commerce-ended", versions=progress(5))
            for n in list(self.actors):
                self.stop(n)
            self.nodes([5, 6])
            tip = max(progress(5))
            self.until(lambda: caught_up(self.read, tip) and self.epoch() >= 3, 260)
            records = self.snapshot()
            save(self.out / "balances.json", {k: self.balance(k) for k in self.addr})
        finally:
            for n in list(self.actors):
                self.stop(n)
            self.close()
        self.consensus_trace()
        audit(self.out, records)
        with (R / "campaigns").open("a") as f:
            f.write(self.name + "\n")


if __name__ == "__main__":
    require(__debug__ and not (R / "checksums.sha256").exists())
    Trial().run(int(sys.argv[1]))
