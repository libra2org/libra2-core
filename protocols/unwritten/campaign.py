"""Disposable deployment and failure injection only. Economic actions live in role.py."""

from evidence import *
import signal, shutil
from nacl.signing import SigningKey

sys.path[:0] = [str(HERE.parent / x) for x in ("institution", "exchange")]
from native import Lab, R, V, L, BIN, sandbox
from replay import audit
from readiness import caught_up


class Trial(Lab):
    def prepare(self, index):
        self.setup()
        self.new("seed", fund=False)
        self.new("publisher")
        self.target = self.addr["publisher"] + "::lot"
        for name in ROLES:
            self.new(name)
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
            timeout=500,
            check=True,
        )
        self.send(
            "publisher",
            "publish_package_txn",
            *[x["value"] for x in load(dest)["args"]],
        )
        keys = {}
        langs = {}
        for i, n in enumerate(["seed", "publisher"] + ROLES + EXTRA):
            (self.out / "archive" / n).mkdir(parents=True)
            if n == "seed":
                continue
            cwd = self.d / ("person-" + n)
            cwd.mkdir(exist_ok=True)
            if n == "returning":
                shutil.copyfile(self.d / "person-founder/secret", cwd / "secret")
            if n == "observer":
                continue
            channel = SigningKey.generate()
            (cwd / "channel").write_bytes(bytes(channel))
            keys[n] = bytes(channel.verify_key).hex()
            langs[n] = LANG[(i + index) % 3]
        rules = dict(
            purpose="Cutting and verified scheduling",
            forbidden=["grants", "loans", "delegation", "reserve spending"],
            vote=[1, 2],
            roles=ROLES,
            reserve=3200000,
            limit=1500000,
            pin=self.pin,
            keys=keys,
            addresses=self.addr,
        )
        cfg = dict(
            index=index,
            pin=self.pin,
            waypoint=self.waypoint,
            addresses=self.addr,
            apis=self.apis,
            target=self.target,
            keys=keys,
            lang=langs,
            rules=rules,
            charter=digest(rules),
        )
        save(self.out / "config.json", cfg)
        for r in self.receipts:
            remember(self.out, cfg, r["role"], r["hash"], r["ms"], 0)

    def launch(self, n):
        cwd = self.d / ("person-" + n)
        policy = cwd / "run.sb"
        policy.write_text(
            (L / "loopback.sb").read_text()
            + f'\n(deny file-read-data file-write* (subpath "{V}/private"))\n(deny file-write* (subpath "{V}"))\n(allow file-read-data file-write* (subpath "{cwd}"))\n(allow file-write* (subpath "{self.out}/archive/{n}"))\n'
        )
        with (self.d / (n + ".log")).open("ab") as f:
            env = {k: os.environ[k] for k in ("NODE", "V", "BIN", "PATH", "HOME", "L")}
            env.update(
                PYTHONPATH=str(ROOT / "libra2-python-sdk"),
                TOKIO_WORKER_THREADS="1",
                PYTHONNOUSERSITE="1",
                NO_PROXY="*",
            )
            child = sp.Popen(
                sandbox(
                    policy,
                    os.environ["LIBRA2_SIGNER_PY"],
                    "-Bu",
                    HERE / "role.py",
                    self.out,
                    n,
                ),
                cwd=cwd,
                env=env,
                stdout=f,
                stderr=sp.STDOUT,
                start_new_session=True,
            )
        self.actors[n] = child
        self.log("launched", actor=n, pid=child.pid)

    def remove_actor(self, n, loss=False):
        p = self.actors.pop(n)
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
        p.wait(timeout=10)
        if loss:
            require(p.returncode == -9, n)
            shutil.rmtree(self.d / ("person-" + n))
        self.log("removed", actor=n, pid=p.pid, code=p.returncode, erased=loss)

    def watch(self, predicate, timeout=460):
        until = time.monotonic() + timeout
        prev = None
        while time.monotonic() < until:
            for n, p in self.actors.items():
                if p.poll() not in (None, 0):
                    raise RuntimeError((n, (self.d / (n + ".log")).read_text()[-980:]))
            paths = records(self.out)
            if paths and paths[-1] != prev:
                prev = paths[-1]
                r = load(prev)
                print(r["version"], r["role"], r["function"], r["success"], flush=True)
            m = next(
                (load(p)["state"] for p in reversed(paths) if load(p)["state"]), None
            )
            if m and predicate(m):
                return
            time.sleep(0.25)
        raise TimeoutError(str(prev))

    def run(self, index):
        self.actors = {}
        box = self.out / "archive"
        try:
            self.prepare(index)
            for name in ["publisher"] + ROLES + EXTRA:
                if name not in ("east", "west", "returning"):
                    self.launch(name)
            self.watch(lambda m: m["mode"] == 3 and m["generation"] == 1)
            for name in ("driver", "coordinator", "gateway", "founder", "primary"):
                self.remove_actor(name, True)
            self.split(4)
            for name in ("east", "west"):
                self.launch(name)
            self.watch(
                lambda m: all(
                    (box / n / "pending-claim.json").exists() for n in ("east", "west")
                )
            )
            held = self.halted()
            t = time.monotonic()
            self.split(7)
            self.kill("v5")
            self.kill("v6")
            progress = []

            def five():
                try:
                    progress[:] = [
                        int(self.read(i)["ledger_version"]) for i in range(5)
                    ]
                    return min(progress) > max(held) + 5
                except OSError:
                    return False

            self.until(five, 200)
            save(
                self.out / "partition.json",
                dict(four=held, five=progress, ms=round(1000 * (time.monotonic() - t))),
            )
            self.nodes([5, 6])
            self.watch(lambda m: m["generation"] >= 2)
            self.launch("returning")
            self.watch(
                lambda m: all(
                    (box / n / (tag + ".json")).exists()
                    for n, tag in [
                        ("returning", "done-stale"),
                        ("store", "done-duplicate"),
                        ("challenger", "done-late"),
                        ("observer", "observed"),
                        ("east", "done-claim"),
                        ("west", "done-claim"),
                    ]
                )
            )
            self.until(
                lambda: caught_up(self.read, load(records(self.out)[-1])["version"]),
                210,
            )
            save(self.out / "balances.json", {n: self.balance(n) for n in self.addr})
        finally:
            for n in list(self.actors):
                self.remove_actor(n)
            self.close()
        self.consensus_trace()
        audit(self.out, [load(p) for p in records(self.out)])
        with (R / "campaigns").open("a") as f:
            f.write(self.name + "\n")


if __name__ == "__main__":
    require(__debug__ and not (R / "checksums.sha256").exists())
    Trial().run(int(sys.argv[1]))
