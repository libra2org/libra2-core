"""Private local IO. The public directory is an untrusted mailbox."""

import os, time, sys, json, subprocess as sp, tempfile, fcntl
from pathlib import Path
from nacl.signing import SigningKey, VerifyKey
from sheet import digest, raw, inspect


def read(p):
    return json.loads(p.read_bytes())


def put(p, x):
    b = raw(x)
    assert len(b) < 4_000_000
    with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, p)


def wait(f, timeout=90):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = f()
        if value:
            return value
        time.sleep(0.04)
    raise TimeoutError(str(f))


def sign(k, tag, data):
    return k.sign(bytes.fromhex(digest(tag, data))).signature.hex()


def valid(key, tag, data, sig):
    try:
        VerifyKey(bytes.fromhex(key)).verify(
            bytes.fromhex(digest(tag, data)), bytes.fromhex(sig)
        )
        return True
    except Exception:
        return False


class Wallet:
    def __init__(self, d):
        self.d = Path(d)
        self.mail = self.d.parent / "public"
        self.conf = read(self.d / "role.json")
        self.id = self.conf["id"]
        self.net = read(self.d / "pin.json")
        self.lock = (self.d / "role.lock").open("a")
        fcntl.flock(self.lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.bin = Path(os.environ["BIN"]) / "factory"
        self.reload()

    def reload(self):
        k = (self.d / "keys").read_bytes()
        self.buy, self.work = SigningKey(k[:32]), SigningKey(k[64:96])

    def watch(self, rev=0, timeout=90):
        def proof():
            a = sp.run([self.bin, "watch", self.d], capture_output=True, timeout=12)
            if a.returncode:
                self.error = a.stderr.decode()[-450:]
                time.sleep(0.13)
                return False
            b, now, version = json.loads(a.stdout.splitlines()[-1])
            if b["rev"] < rev:
                time.sleep(0.10)
                return False
            assert b["rev"] == 0 or b["deployment"] == self.net
            self.book = b
            self.now = now
            self.version = version
            return True

        try:
            wait(proof, timeout)
        except TimeoutError:
            raise RuntimeError(
                getattr(self, "error", "pending") + " waiting for " + str(rev)
            )
        return self.book

    def broadcast(self, action, end=None, proofs=None, actor=None):
        i = self.id
        d = self.d
        b = self.book
        rev = b["rev"] + 1
        actor = i if actor is None else actor
        assert 0 <= i < 3 and (actor == i or proofs)
        proposal = dict(
            actor=actor,
            payer=i,
            action=action,
            until=end or self.now + 26_000_000,
            endorsements=proofs or [],
        )
        put(d / "proposal.json", proposal)
        lane = self.conf.get("client", "rust") if not proofs else "rust"
        if lane == "rust":
            cmd = [self.bin, "submit", d]
        elif lane == "python":
            cmd = [sys.executable, "-B", os.environ["PYCLIENT"], d]
        else:
            cmd = [os.environ["NODE"], os.environ["TSCLIENT"], d]
        result = sp.run(cmd, capture_output=True, timeout=25)
        if result.returncode:
            raise RuntimeError((lane, result.stderr.decode()[-1000:]))
        put(
            d / f"broadcast-{rev}.json",
            dict(client=lane, rev=rev, hash=read(self.mail / f"tx-{rev}.json")[1]),
        )
        return rev

    def start(self):
        b = self.watch()
        if not b["rev"]:
            if self.id == 0:
                put(
                    self.mail / "activation",
                    [
                        self.net,
                        1,
                        0,
                        0,
                        0,
                        self.now + 27_000_000,
                        {"Activate": self.net},
                    ],
                )
            wait(lambda: (self.mail / "activation").exists())
            c = read(self.mail / "activation")
            assert c == [self.net, 1, 0, 0, 0, c[5], {"Activate": self.net}]
            put(self.mail / f"approve{self.id}", sign(self.buy, "intent", c))
            if self.id == 0:
                wait(
                    lambda: all((self.mail / f"approve{i}").exists() for i in range(3))
                )
                self.broadcast(
                    c[6], c[5], [read(self.mail / f"approve{i}") for i in range(3)]
                )
            self.watch(1)
        put(self.d / "ready", self.book["rev"])
