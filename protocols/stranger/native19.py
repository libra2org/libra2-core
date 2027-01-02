"""Chain-4 authorization and offline receipt reader. Never issue a replacement on uncertain execution."""

import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import time
from channel import digest, encode, keyfile, load, public, require, save, uint, word

OPS = {
    "publisher": ["form"],
    "registry": ["permit"],
    "steward": ["grant", "resolve", "suspend"],
    "member": [
        "join",
        "deliver",
        "consume",
        "order",
        "leave",
        "refund",
        "rotate",
        "hold",
        "withdraw",
    ],
}


def short(s):
    return s.removeprefix("0x").zfill(64)


def note(event, **data):
    with Path("record.ndjson").open("ab") as f:
        f.write(encode(dict(event=event, ms=time.time_ns() // 1000000, **data)) + b"\n")


def restport(url):
    require(re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/v1", url))
    p = uint(url.split(":")[-1].split("/")[0])
    require(1024 <= p < 65536)
    return p


def get(url, path=""):
    c = http.client.HTTPConnection("127.0.0.1", restport(url), timeout=5)
    try:
        c.request("GET", "/v1" + path)
        r = c.getresponse()
        if r.status != 200:
            raise OSError(r.status)
        # A page that carries the package publication exceeds two MiB.
        return json.loads(r.read(1 << 23))
    finally:
        c.close()


def readproof(root, pin, wp, h, live=False):
    word(h)
    dest = root / "proofs" / (h + ".bcs")
    res = subprocess.run(
        [
            Path(os.environ["BIN"]) / "agent-wallet",
            "stranger-proof" if live and not dest.exists() else "stranger-replay",
            root,
            pin,
            wp,
            "0x" + h,
            dest,
        ],
        capture_output=True,
        timeout=80,
    )
    require(res.returncode == 0, res.stderr.decode()[-440:])
    x = json.loads(res.stdout)
    require(x["tx_hash"] == "0x" + h and x["native_pin"] == pin and x["waypoint"] == wp)
    return x


class Wallet:
    def __init__(self, c, publisher, apis):
        self.c = c
        self.apis = apis
        self.pin = c["pin"]
        self.pk = public(keyfile("secret"))
        self.addr = hashlib.sha3_256(word(self.pk) + b"\0").hexdigest()
        self.target = "0x" + publisher + "::lot"
        self.member = c["type"] == "member"
        word(publisher)
        self.permit = dict(
            pin=c["pin"],
            target=self.target,
            address="0x" + self.addr,
            floor=0,
            units=10000,
            ops=OPS[c["type"]],
        )
        Path("proofs").mkdir(exist_ok=True)
        if Path("bound.json").exists():
            require(load("bound.json") == self.permit)
        else:
            save("bound.json", self.permit)
        if Path("pending.json").exists():
            self.submit(load("pending.json")["q"], True)

    def read(self, path=""):
        for base in self.apis:
            try:
                return get(base, path)
            except OSError:
                pass
        raise OSError("no endpoint")

    def state(self):
        m = self.read(
            "/accounts/"
            + self.target.split(":")[0]
            + "/resource/"
            + self.target
            + "::Market"
        )["data"]
        require(
            short(m["pin"]) == self.pin and short(m["charter"]) == self.c["charter"]
        )
        return m

    def action(self, op, *args, lost=False, negative=False):
        require(op in self.permit["ops"])
        if op == "order":
            require(len(args) == 7 and 120000 <= args[6] <= self.c["limit"])
            require(args[3] in [1, 2] and 10 <= args[4] <= 89 and 10 <= args[5] <= 89)
            if not negative:
                q = load("buy-" + word(args[0]).hex() + ".json")
                require(q == list(args) and q[1] != self.addr)
        if op == "permit":
            require(load("authority.json") == list(args))
        if op == "grant":
            require(args[1] == self.c["opening"] and args[0] in load("capital.json"))
        if op == "consume" and not negative:
            require(
                load("used-" + word(args[0]).hex() + ".json")["receipt"] == list(args)
            )
        q = dict(pin=self.pin, op=op, args=[self.pin, *args], lost=lost)
        save("authorized.json", q)
        return self.submit(q, negative)

    def submit(self, q, allow_abort):
        require(q == load("authorized.json") and q["pin"] == self.pin)
        start = time.monotonic()
        for base in self.apis:
            save("mandate.json", dict(self.permit, port=restport(base)))
            try:
                p = subprocess.run(
                    self.c["sdk"], input=encode(q), capture_output=True, timeout=72
                )
            except subprocess.TimeoutExpired:
                continue
            if not p.returncode:
                break
            note("unavailable", reason=p.stderr.decode()[-190:])
        else:
            raise RuntimeError("uncertain transaction")
        h = p.stdout.decode().strip().removeprefix("0x")
        word(h)
        for attempt in range(6):
            try:
                x = readproof(Path.cwd(), self.pin, self.c["waypoint"], h, True)
                break
            except ValueError:
                if attempt == 5:
                    raise
                time.sleep(1)
        require(
            x["payer"] == self.addr
            and x["function"] == q["op"]
            and short(x["module"].split("::")[0]) == self.target[2:-5]
        )

        def arg(a):
            return (
                a.to_bytes(8, "little").hex()
                if type(a) == int
                else "20" + word(a).hex()
            )

        require(x["args"] == list(map(arg, q["args"])))
        note(
            "receipt",
            op=q["op"],
            hash=h,
            success=x["success"],
            gas=x["gas"],
            version=x["version"],
            lost=q.get("lost", False),
            elapsed=round(1000 * (time.monotonic() - start)),
        )
        Path("pending.json").unlink(missing_ok=True)
        require(x["success"] or allow_abort, x["execution"])
        return h, x["success"]
