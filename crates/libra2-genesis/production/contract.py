"""Private local IO. The public directory is an untrusted mailbox."""

import os, time, sys, json, subprocess as sp, tempfile, fcntl
from pathlib import Path
from nacl.signing import SigningKey, VerifyKey
import hashlib


def raw(data):
    return json.dumps(data, separators=(",", ":"), ensure_ascii=True).encode()


def digest(tag, data):
    return hashlib.sha256(
        b"LIBRA2/040/" + tag.encode() + bytes(1) + raw(data)
    ).hexdigest()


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
        self.bin = Path(os.environ["BIN"]) / "production"
        self.reload()

    def reload(self):
        k = (self.d / "keys").read_bytes()
        self.buy, self.work = SigningKey(k[:32]), SigningKey(k[64:96])

    def watch(self, rev=0, timeout=90):
        next_retry = time.monotonic() + 2
        attempts = 0

        def proof():
            nonlocal next_retry, attempts
            try:
                a = sp.run([self.bin, "watch", self.d], capture_output=True, timeout=15)
            except sp.TimeoutExpired:
                self.error = "local proof service timed out"
                return False
            if a.returncode:
                self.error = a.stderr.decode()[-450:]
                time.sleep(0.13)
                return False
            b, now, version = json.loads(a.stdout.splitlines()[-1])
            if b["rev"] < rev:
                # A restart may discard a mempool acknowledgement. Only the
                # original payer retransmits and only from its immutable outbox.
                if (
                    time.monotonic() >= next_retry
                    and attempts < 8
                    and b["rev"] + 1 == rev
                    and (self.d / f"signed-{rev}.bcs").is_file()
                    and now < read(self.d / "proposal.json")["until"]
                ):
                    attempts += 1
                    next_retry = time.monotonic() + 2
                    self.relay(rev)
                    put(self.d / f"retry-{rev}.report", dict(attempts=attempts, at=now))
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
        lane = "rust"
        cmd = [self.bin, "submit", d]
        slot = d / f"signed-{rev}.bcs"
        hint = self.mail / f"tx-{rev}.json"
        for attempt in range(3):
            try:
                result = sp.run(cmd, capture_output=True, timeout=25)
                if result.returncode == 0:
                    break
                reason = result.stderr.decode()[-1000:]
            except sp.TimeoutExpired:
                reason = "broadcast timed out"
            if slot.exists() and hint.exists():
                # An uncertain HTTP result is not permission to sign a new order.
                self.relay(rev)
                self.watch(rev)
                break
            if "timed out" not in reason or attempt == 2:
                raise RuntimeError((lane, reason))
        put(
            d / f"broadcast-{rev}.json",
            dict(client=lane, rev=rev, hash=read(self.mail / f"tx-{rev}.json")[1]),
        )
        return rev

    def relay(self, rev):
        import urllib.request, urllib.error

        addr = read(self.d / "deployment.json")["api"]
        assert addr.startswith("127.0.0.1:") and addr.split(":")[1].isdigit()
        assert read(self.mail / f"tx-{rev}.json")[0] == self.id
        tx = (self.d / f"signed-{rev}.bcs").read_bytes()
        request = urllib.request.Request(
            "http://" + addr + "/v1/transactions",
            tx,
            {"Content-Type": "application/x.libra2.signed_transaction+bcs"},
        )
        for _ in range(3):
            try:
                with urllib.request.urlopen(request, timeout=4):
                    break
            except (OSError, urllib.error.HTTPError):
                # A duplicate can already be pending or committed. Require proof.
                time.sleep(0.2)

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
