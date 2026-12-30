"""Genesis XII isolated lab. The fault driver receives public data and signed transactions."""

import os, json, sys, subprocess as sp, time, urllib.request, urllib.error, hashlib, concurrent.futures as cf
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sovereign"))
from chain import Chain, L, BIN, R, V, sandbox, put


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def need(ok, msg):
    if not ok:
        raise ValueError(str(msg)[:400])


def address(value):
    """Decode the variable-width REST representation into a 32-byte address."""
    import re

    need(isinstance(value, str) and re.fullmatch(r"0x[0-9a-fA-F]{1,64}", value), "invalid address")
    return value[2:].lower().zfill(64)


class Lab(Chain):
    setup_command = "setup-org"

    def __init__(self):
        super().__init__("e2p1c1")
        self.addr = {}
        self.receipts = []
        self.target = ""

    def boot(self):
        from operators_xii import prepare

        prepare(self)
        super().boot()

    def nodes(self, ids=range(7), split=7):
        from operators_xii import bind

        if not (self.out / "operators.json").exists():
            bind(self)
        super().nodes(ids, split)

    def read(self, i=0, path=""):
        for n in range(3):
            if "v" + str(i) in self.children and self.children["v" + str(i)].poll() is not None:
                raise RuntimeError("validator exited " + str(i))
            try:
                return super().read(i, path)
            except TimeoutError:
                if n == 2:
                    raise
                time.sleep(0.4)

    def kill(self, label):
        child = self.children.pop(label, None)
        if child:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=12)
            self.log("stopped", process=label, code=child.returncode)

    def sign(self, name, **data):
        path = self.d / ("owner0" if name == "seed" else "person-" + name)
        if data["mode"] == "new":
            path.mkdir(exist_ok=name == "seed")
            rule = (
                L / "offline.sb"
            ).read_text() + f'\n(deny file-read-data file-write* (subpath "{self.d}"))\n(allow file-read-data file-write* (subpath "{path}"))\n'
            (path / "sign.sb").write_text(rule)
        python = Path(os.environ.get("LIBRA2_SIGNER_PY", sys.executable))
        env = dict(
            PATH="/usr/bin:/bin",
            PYTHONNOUSERSITE="1",
            PYTHONPATH=str(HERE.parents[2] / "libra2-python-sdk"),
        )
        result = sp.run(
            sandbox(path / "sign.sb", python, "-B", HERE / "signer.py"),
            cwd=path,
            input=json.dumps(dict(data, pin=self.pin)),
            text=True,
            capture_output=True,
            env=env,
            timeout=20,
        )
        need(not result.returncode, result.stderr[-380:])
        return json.loads(result.stdout)

    def new(self, name, role=None, fund=True):
        self.addr[name] = self.sign(name, mode="new", role=role or name)
        if fund:
            self.send("seed", "transfer", self.addr[name], 80_000_000)
            self.until(
                lambda: min(int(self.read(i)["ledger_version"]) for i in range(4))
                >= self.receipts[-1]["version"]
            )
        return self.addr[name]

    def balance(self, name):
        return int(
            self.read(0, "/accounts/" + self.addr[name] + "/balance/0x1::libra2_coin::Libra2Coin")
        )

    def send(self, name, op, *args, seat=0, expected=True, barrier=None, lost=False):
        addr = self.addr[name]
        head = self.read(seat)
        seq = int(self.read(seat, "/accounts/" + addr)["sequence_number"])
        exp = int(head["ledger_timestamp"]) // 1000000 + 100
        packet = self.sign(
            name, mode="sign", target=self.target, op=op, args=args, seq=seq, exp=exp
        )
        raw = bytes.fromhex(packet["tx"])
        txid = (
            "0x"
            + hashlib.sha3_256(
                hashlib.sha3_256(b"LIBRA::Transaction").digest() + b"\x00" + raw
            ).hexdigest()
        )
        if lost:
            put(self.d / ("pending-" + name + ".json"), dict(hash=txid, sequence=seq))
        req = urllib.request.Request(
            "http://" + self.apis[seat] + "/v1/transactions",
            data=raw,
            headers={"Content-Type": "application/x.libra2.signed_transaction+bcs"},
        )
        if barrier:
            barrier.wait(timeout=12)
        begin = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                reply = {"hash": txid} if lost else json.load(res)
        except urllib.error.HTTPError as e:
            raise RuntimeError((name, op, seq, e.read()[:340])) from None
        except (TimeoutError, ConnectionError):
            # Lost transport is not a release of authorization. Recover by the
            # locally derived hash without creating another sequence number.
            reply = {"hash": txid}
        need(reply["hash"] == txid, ("signed hash", reply["hash"], txid))
        for _ in range(360):
            try:
                row = self.read(0, "/transactions/by_hash/" + txid)
                if "success" in row:
                    break
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
            time.sleep(0.12)
        else:
            raise TimeoutError(txid)
        info = dict(
            sender=addr[2:],
            role=name,
            sequence=seq,
            hash=txid,
            version=int(row["version"]),
            function=op,
            gas=int(row["gas_used"]) * int(row["gas_unit_price"]),
            success=row["success"],
            args=packet["args"],
            bytes=len(raw),
            ms=round((time.monotonic() - begin) * 1000),
            epoch=self.epoch(),
            endpoint=seat,
            expiration=exp,
        )
        self.receipts.append(info)
        print(info["version"], name, op, info["success"], info["gas"], flush=True)
        if expected != None:
            need(row["success"] == expected, row["vm_status"])
        if not row["success"]:
            need(self.target.split("::")[-1] in row["vm_status"], row["vm_status"])
        return info

    def state(self, seat=0):
        return self.read(
            seat, "/accounts/" + self.org + "/resource/" + self.target + "::Institution"
        )["data"]

    def form(self):
        self.setup()
        self.new("seed", fund=False)
        self.new("publisher")
        self.target = self.addr["publisher"] + "::agent_org"
        dest = self.d / "payload.json"
        sp.run(
            sandbox(
                L / "offline.sb",
                BIN / "libra2",
                "move",
                "build-publish-payload",
                "--package-dir",
                HERE / "coop",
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
        roster = [
            self.new(r)
            for r in ("founder", "controller", "guardian", "verifier", "maker", "procA", "procB")
        ]
        self.org = roster[0]
        self.charter = dict(
            domain=self.pin,
            roles=roster,
            service="cut-stock",
            profile="AgentOrg/1",
            budget=100,
            reserve=10,
            expiry=self.now() + 3600,
            approvals=["controller", "guardian"],
            threshold=20,
            capital=11,
        )
        self.send(
            "founder",
            "create",
            digest(self.charter),
            roster,
            self.charter["expiry"],
            11,
            10,
            100,
            20,
        )
        need(int(self.state()["capital"]["value"]) == 11, "capital")

    def now(self):
        return int(self.read()["ledger_timestamp"]) // 1000000


if __name__ == "__main__":
    l = Lab()
    try:
        l.form()
        print(l.state()["generation"], l.balance("founder"))
    finally:
        l.close()
