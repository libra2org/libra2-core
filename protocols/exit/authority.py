"""Authorized signer interface of one principal. Keys never leave this directory.

A replacement client holds no key. It asks this service, over loopback, for one of a
fixed set of typed operations. The service enforces a precommitted policy that it signed
before the first order, logs every request with its decision, and never returns a key,
an identifier of an earlier order, or any journal. ``python authority.py <port>``.
"""

import hashlib, json, os, sys, time, http.server
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "continuity"))
sys.path.insert(0, str(HERE.parent / "stranger"))
import native19
from worker import Firm, record, HOME
from roles import LIMIT, ZERO, check, normalize
from channel import load, save, keyfile

KEEPERS = ("keeper", "relief")


def canonical(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":")).encode()


class Signer(Firm):
    def __init__(self):
        super().__init__()
        self.policy = load("policy.json")
        check(self.policy["principal"] == self.id and self.policy["pin"] == self.pin)
        self.fresh = self.policy["replacement"]
        self.granted = None
        self.spent = 0
        if not Path("policy.sig").exists():
            sk = keyfile("secret")
            pk = sk.public_key().public_bytes_raw()
            check(hashlib.sha3_256(pk + b"\0").hexdigest() == self.id)
            sig = sk.sign(b"ALink/24-policy\0" + canonical(self.policy))
            save("policy.sig", dict(publicKey=pk.hex(), signature=sig.hex(), ms=time.time_ns() // 1000000))
        record("policy", sha256=hashlib.sha256(canonical(self.policy)).hexdigest())

    def wallet(self, key):
        os.chdir(self.paths[key])
        if key not in self.wallets:
            native19.OPS["industry"] = (
                ["grant", "consume", "hold", "suspend", "leave"] if key == self.name else ["grant", "order", "backed"]
            )
            # The principal's own wallet was bound to the admission-time operation set. Its
            # signer interface rebinds it to the exit set, keeping the prior binding on record.
            prior = Path("bound.json")
            if prior.exists():
                old = load("bound.json")
                if old.get("ops") != native19.OPS["industry"]:
                    prior.rename("bound-prior.json")
                    record("rebound", key=key, priorOps=old.get("ops"), ops=native19.OPS["industry"])
            w = native19.Wallet(dict(self.c, type="industry"), self.a["publisher"], self.urls)
            check(w.addr == self.a[key])
            self.wallets[key] = w
        return self.wallets[key]

    def send(self, key, op, *args):
        try:
            w = self.wallet(key)
            check(op in w.permit["ops"])
            q = dict(pin=self.pin, op=op, args=[self.pin, *args], lost=False)
            save("authorized.json", q)
            h, ok = w.submit(q, True)
            record("signed", function=op, hash=h, key=key, success=ok)
            return h, ok
        finally:
            os.chdir(HOME)

    def now(self):
        return int(self.read("")["ledger_timestamp"]) // 1000000

    def serve(self, op, a):
        worker = self.fresh["worker"]
        if op == "grant":
            supplier, limit, until = a["supplier"], a["limit"], a["until"]
            check(self.granted is None, "one fresh worker, one grant")
            check(type(limit) is int and 0 < limit <= self.fresh["limit"], "limit above the signer's policy")
            m = self.state()
            p = next(x for x in m["people"] if x["id"] == supplier)
            check(p["role"] == 2 and p["joined"] and not p["retired"], "supplier")
            now = self.now()
            check(type(until) is int and now < until <= min(now + 3600, self.fresh["until"]), "until")
            args = (self.id, self.a[worker], supplier, limit, until)
            h1, ok1 = self.send(self.name, "grant", *args)
            check(ok1, "grant refused natively")
            h2, ok2 = self.send(worker, "grant", *args)
            check(ok2, "consent refused natively")
            self.granted = dict(supplier=supplier, limit=limit, until=until)
            return dict(hashes=[h1, h2], worker=self.a[worker])
        if op == "backed":
            check(self.granted and a["seller"] == self.granted["supplier"], "no grant for this supplier")
            fee, lot = a["fee"], a["lot"]
            check(type(fee) is int and type(lot) is int and 0 <= fee <= 200000 and lot in self.fresh["lots"], "lot or fee outside policy")
            check(120000 <= a["price"] <= 450000 and a["price"] + fee <= self.granted["limit"] - self.spent, "price outside grant")
            check(a["preferred"] in [ZERO, *[self.a[x] for x in KEEPERS if x in self.a]], "keeper")
            record("exposure", job=a["id"], price=a["price"], ceiling=fee, total=fee + a["price"], lot=lot, preferred=a["preferred"])
            # A fixed-bounty first cut is an uncovered `order`; only a positive ceiling is a `backed` cover.
            if fee:
                h, ok = self.send(worker, "backed", a["id"], a["seller"], a["price"], a["a"], a["b"], a["preferred"], 6 * fee + lot)
            else:
                h, ok = self.send(worker, "order", a["id"], a["seller"], a["price"], a["a"], a["b"], ZERO, lot)
            if ok:
                self.spent += a["price"] + fee
            return dict(hash=h, success=ok)
        if op in ("consume", "hold"):
            h, ok = self.send(self.name, op, a["id"])
            return dict(hash=h, success=ok)
        if op == "suspend":
            h, ok = self.send(self.name, "suspend", a["worker"])
            return dict(hash=h, success=ok)
        if op == "leave":
            h, ok = self.send(self.name, "leave", self.id)
            return dict(hash=h, success=ok)
        if op == "policy":
            return dict(policy=self.policy, **load("policy.sig"))
        raise ValueError("unknown operation")


def main(port):
    signer = Signer()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0"))
            check(0 < n <= 65536)
            req = json.loads(self.rfile.read(n))
            op = req.get("op")
            started = time.time_ns()
            try:
                out = signer.serve(op, req)
                out = dict(ok=True, **out)
            except Exception as e:  # noqa: BLE001 - every refusal is reported, never hidden
                out = dict(ok=False, reason=str(e)[:300])
            record("request", op=op, args={k: v for k, v in req.items() if k != "op"}, decision=out, us=(time.time_ns() - started) // 1000)
            body = json.dumps(out).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = http.server.HTTPServer(("127.0.0.1", port), Handler)
    srv.timeout = 0.5
    record("listening", port=port)
    end = time.monotonic() + 1500
    while time.monotonic() < end and not Path("pause").exists():
        srv.handle_request()
    srv.server_close()


if __name__ == "__main__":
    main(int(sys.argv[1]))
