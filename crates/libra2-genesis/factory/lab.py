"""Local operator. No participant secret is loaded by the experiment supervisor."""

from wire import *
from sheet import FIXTURE
import shutil, urllib.request, contextlib, resource, re, signal

V = Path(os.environ["V"])
R = Path(os.environ["R"])
L = Path(os.environ["L"])
BIN = Path(os.environ["BIN"])
EXE = BIN / "factory"
ROOT = Path(os.environ["ROOT"])
F = Path(os.environ["FACT"])


def sandbox(rule, *a):
    return ["/usr/bin/sandbox-exec", "-f", rule, *a]


def health(addr):
    with urllib.request.urlopen(
        "http://" + addr + "/v1/accounts/0x1/resource/0x1::genesis_v2::Profile",
        timeout=1,
    ) as f:
        return json.load(f)["data"]


def audit(out):
    d = V / "private" / out.name
    cfg = read(out / "deployment.json")
    cmd = sandbox(L / "offline.sb", EXE, "audit", d, cfg["anchor"]["waypoint"])
    run = sp.run(cmd, timeout=180, capture_output=True, text=True)
    if run.returncode:
        raise RuntimeError(run.stderr[-1000:])
    history = [json.loads(x) for x in run.stdout.splitlines() if x.startswith("{")]
    assert len(history) == 8 and all(
        x["status"] == "PASS" and x["power"] == 70 and x["threshold"] == 47
        for x in history[1:]
    )
    assert cfg["anchor"] == history[0]["anchor"]
    f = out / "proof.json"
    if f.exists():
        assert read(f) == history
    else:
        put(f, history)
    return history[0]


def goal(n, task, cap=9, ttl=23000000):
    return dict(job=n, task=task, budget=cap, ttl_us=ttl, deadline_ms=30000)


class Lab:
    def __init__(self, mode, arm="learning", swap=False, clients=("rust",) * 3):
        self.mode = mode
        self.arm = arm
        self.swap = swap
        self.clients = clients
        self.name = mode + "-" + str(time.time_ns())
        self.d = V / "private" / self.name
        self.out = R / self.name
        self.d.mkdir()
        self.out.mkdir()
        self.mail = self.d / "public"
        self.mail.mkdir()
        self.roles = [self.d / f"s{i}" for i in range(3)]
        self.start = time.monotonic()
        self.events = []
        self.children = {}
        self.active = V / "active" / self.name
        self.active.touch()
        self.env = {
            k: os.environ[k]
            for k in (
                "PYCLIENT",
                "TSCLIENT",
                "NODE",
                "BIN",
                "LIBRA2_DISABLE_TELEMETRY",
                "APTOS_DISABLE_TELEMETRY",
                "TOKIO_WORKER_THREADS",
                "RAYON_NUM_THREADS",
            )
        }
        self.env.update(
            PATH="/opt/homebrew/bin:/usr/bin:/bin",
            PYTHONNOUSERSITE="1",
            PYTHONDONTWRITEBYTECODE="1",
        )
        print(self.name, flush=True)

    def log(self, label, **data):
        item = dict(
            event=label, seconds=round(time.monotonic() - self.start, 4), **data
        )
        self.events.append(item)
        put(self.out / "events.json", self.events)

    def spawn(self, label, rule, cmd, cwd=None):
        assert label not in self.children
        with (self.d / (label + ".log")).open("ab") as out:
            self.children[label] = sp.Popen(
                sandbox(rule, *cmd),
                cwd=cwd or self.d,
                stdout=out,
                stderr=sp.STDOUT,
                stdin=sp.DEVNULL,
                env=self.env,
                start_new_session=True,
            )
        self.log("started", process=label)

    def kill(self, label):
        child = self.children.pop(label, None)
        if child:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
            child.wait(timeout=6)
            self.log("stopped", process=label, code=child.returncode)

    def until(self, f, timeout=110):
        def check():
            if self.active.with_suffix(".stop").exists():
                raise InterruptedError("operator shutdown")
            for name, proc in self.children.items():
                if proc.poll() != None:
                    if proc.returncode == 71 and name == "agent0":
                        continue
                    raise RuntimeError(
                        name
                        + " exited "
                        + (self.d / (name + ".log")).read_text()[-600:]
                    )
            return f()

        wait(check, timeout)

    def nodes(self, ids=range(7), split=7):
        for i in ids:
            wd = self.d / "nodes" / str(i)
            rule = (L / "loopback.sb").read_text()
            for j in range(7):
                if (i < split) != (j < split):
                    ports = re.findall(
                        r"listen_address: /ip4/127.0.0.1/tcp/(\d+)",
                        (self.d / "nodes" / str(j) / "node.yaml").read_text(),
                    )
                    assert len(ports) == 3
                    for port in ports:
                        rule += (
                            f'(deny network-outbound (remote ip "localhost:{port}"))\n'
                        )
            path = wd / "node.sb"
            path.write_text(rule)
            self.spawn(f"v{i}", path, [BIN / "libra2-node", "-f", "node.yaml"], wd)

    def synced(self, rev=None, ids=range(7)):
        try:
            books = [health(self.apis[i]) for i in ids]
            return all(x == books[0] for x in books) and (
                rev is None or int(books[0]["rev"]) == rev
            )
        except Exception:
            return False

    def role(self, i, script="market.py"):
        d = self.roles[i]
        policy = '(version 1)\n(allow default)\n(deny network*)\n(deny file-read-data file-write* (subpath "/Users"))\n'
        for addr in (self.cfg["api"], self.cfg["backup"]):
            policy += f'(allow network* (local ip "localhost:*") (remote ip "localhost:{addr.split(":")[-1]}"))\n'
        for path in [
            F,
            EXE,
            ROOT / "libra2-python-sdk",
            ROOT / "libra2-ts-sdk",
            Path(os.environ["NODE"]).parent,
            Path(os.environ["PY"]).parent.parent,
            Path(os.environ["TSCLIENT"]).parent.parent,
            Path(os.environ["PYCLIENT"]).parent.parent,
        ]:
            if path.resolve() in self.d.resolve().parents or path.resolve() == self.d.resolve():
                raise ValueError("public tools must be separate from private runs")
            policy += f'(allow file-read-data (subpath "{path}"))\n'
        for path in (d, self.mail):
            policy += f'(allow file-read-data file-write* (subpath "{path}"))\n'
        profile = self.d / f"role{i}.sb"
        profile.write_text(policy)
        assert (
            sp.run(
                sandbox(profile, "/bin/cat", self.roles[(i + 1) % 3] / "keys"),
                stderr=sp.DEVNULL,
                stdout=sp.DEVNULL,
            ).returncode
            != 0
        )
        self.spawn(f"agent{i}", profile, [os.environ["PY"], "-B", F / script, d], d)

    def setup(self, script="market.py", extra=None):
        for i, d in enumerate(self.roles + [self.d / "issuer"]):
            d.mkdir()
            sp.run(sandbox(L / "offline.sb", EXE, "keys", d), check=True)
            shutil.copyfile(
                d / "public.json",
                self.d / (f"agent{i}.json" if i < 3 else "issuer.json"),
            )
        sp.run(sandbox(L / "loopback.sb", EXE, "setup", self.d), check=True)
        self.cfg = read(self.d / "deployment.json")
        self.apis = read(self.d / "api.json")
        for f in ["deployment.json", "pin.json"]:
            for d in [self.out, *self.roles, self.d / "issuer"]:
                shutil.copyfile(self.d / f, d / f)
        for i, d in enumerate(self.roles):
            cfg = dict(
                id=i,
                arm=self.arm,
                provide=i != 0,
                solver=([0, 1, 0] if self.swap else [0, 0, 1])[i],
                client=self.clients[i],
                keeper=0,
            )
            if extra:
                cfg.update(extra.get(i, {}))
            put(d / "role.json", cfg)
        self.nodes()
        self.until(lambda: self.synced(0))
        for i in [1, 2, 0]:
            self.role(i, script)
        self.until(lambda: all((d / "ready").exists() for d in self.roles))
        self.log("active")

    def demand(self, i, g):
        put(self.roles[i] / ("goal-" + str(g["job"])), g)

    def result(self, i, n):
        p = self.roles[i] / f"done-{n}"
        self.until(p.exists)
        row = read(p)
        self.log(
            "consumption",
            actor=i,
            job=n,
            decision=row["action"],
            sheets=row["sheets"],
            price=row["paid"],
        )
        return row

    def close(self):
        for name in list(self.children):
            self.kill(name)
        self.active.unlink(missing_ok=True)
        self.active.with_suffix(".stop").unlink(missing_ok=True)
        for i, d in enumerate(self.roles):
            log = self.d / f"agent{i}.log"
            if log.exists():
                shutil.copyfile(log, self.out / f"agent{i}.log")

    def finish(self):
        self.until(self.synced)
        time.sleep(0.45)
        self.close()
        for i, d in enumerate(self.roles):
            for pattern in [
                "ledger.json",
                "broadcast-*",
                "cost-*",
                "role.json",
                "done-*",
                "*.report",
            ]:
                for p in d.glob(pattern):
                    shutil.copyfile(p, self.out / f"s{i}-{p.name}")
        shutil.copytree(self.mail, self.out / "mail")
        evidence = audit(self.out)
        self.log(
            "verified",
            rev=evidence["terminal"]["rev"],
            cash=evidence["terminal"]["cash"],
        )
        return evidence


def demo(mode):
    a = Lab(mode)
    try:
        a.setup()
        a.until(lambda: all((a.mail / ("ad-" + str(i))).exists() for i in (1, 2)))
        a.demand(0, goal(0, FIXTURE))
        print(a.result(0, 0)["action"], flush=True)
        a.finish()
    finally:
        a.close()


if __name__ == "__main__":
    demo(sys.argv[1])
