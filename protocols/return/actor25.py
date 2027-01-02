"""One organization of the return laboratory. Keys stay in this directory.

  tx      one typed charter call from this party's own wallet, with its authenticated outcome
  hold    sign a charter call and return the bytes without sending them
  supply  a supplier that delivers every order unless its own private fault list says otherwise
  office  an admission office: reopens the door on a request signed by the current controller
  signer  the principal's signer interface for a replacement client that holds no key
"""
import hashlib, http.client, http.server, json, os, secrets, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in ("continuity", "stranger"):
    sys.path.insert(0, str(HERE.parent / p))
import native19
from channel import keyfile, load, save
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from roles import ZERO, check, normalize, serial, witness

HOME = Path.cwd()
OPS = "form permit join grant suspend rotate leave withdraw order deliver consume hold resolve refund rejoin".split()
DOMAIN = b"ALink/25-return\0"
sha3 = lambda b: hashlib.sha3_256(b).digest()
DONE = dict(already=True, success=True, gas=0)   # the ledger already shows this step
canon = lambda v: json.dumps(v, sort_keys=True, separators=(",", ":")).encode()


def note(event, **kw):
    with (HOME / "actor.ndjson").open("a") as f:
        print(json.dumps(dict(event=event, ms=time.time_ns() // 1000000, **kw), sort_keys=True), file=f, flush=True)


class Party:
    def __init__(self):
        self.c = load("firm.json"); self.a = self.c["addresses"]; self.name = self.c["name"]; self.id = self.a[self.name]; self.pin = self.c["pin"]
        self.urls = self.c["apis"]; self.paths = {self.name: HOME, **{k: Path(v) for k, v in self.c["children"].items()}}; self.wallets = {}

    def read(self, path=""):
        for base in self.urls:
            try: return native19.get(base, path)
            except OSError: pass
        raise OSError("no ledger endpoint")

    def state(self):
        t = "0x" + self.a["publisher"]
        m = normalize(self.read(f"/accounts/{t}/resource/{t}::lot::Market")["data"]); check(m["pin"] == self.pin); return m

    def me(self, m=None):
        return next(p for p in (m or self.state())["people"] if p["id"] == self.id)

    def now(self):
        return int(self.read()["ledger_timestamp"]) // 1000000

    def tx(self, key, op, *args):
        try:
            os.chdir(self.paths[key])
            if key not in self.wallets:
                native19.OPS["industry"] = OPS
                w = native19.Wallet(dict(self.c, type="industry"), self.a["publisher"], self.urls); check(w.addr == self.a[key]); self.wallets[key] = w
            q = dict(pin=self.pin, op=op, args=[self.pin, *args], lost=False)
            save("authorized.json", q)
            h, ok = self.wallets[key].submit(q, True)
            x = native19.readproof(Path.cwd(), self.pin, self.c["waypoint"], h, False)
        finally:
            os.chdir(HOME)
        r = dict(op=op, key=key, hash=h, success=ok, execution=x["execution"], gas=x["gas"], version=x["version"])
        note("tx", **r); return r

    def hold(self, key, op, *args, life=1500):
        """The same bytes the wallet would send, signed and never submitted."""
        le = lambda n: n.to_bytes(8, "little"); vec = lambda b: bytes([len(b)]) + b
        enc = lambda a: le(a) if type(a) is int else b"\x20" + bytes.fromhex(a)
        sk = keyfile(self.paths[key] / "secret"); pk = sk.public_key().public_bytes_raw()
        seq = int(self.read("/accounts/0x" + self.a[key])["sequence_number"])
        args = [self.pin, *args]
        raw = (bytes.fromhex(self.a[key]) + le(seq) + b"\x02" + bytes.fromhex(self.a["publisher"]) + vec(b"lot") + vec(op.encode()) + b"\0" + bytes([len(args)])
               + b"".join(vec(enc(a)) for a in args) + le(10000) + le(100) + le(self.now() + life) + b"\x04")
        blob = raw + b"\0\x20" + pk + b"\x40" + sk.sign(sha3(b"LIBRA::RawTransaction") + raw)
        h = sha3(sha3(b"LIBRA::Transaction") + b"\0" + blob).hex()
        note("held", op=op, key=key, hash=h, sequence=seq); return dict(blob=blob.hex(), hash=h)

    # --- returning ------------------------------------------------------------------
    def request(self):
        """A return request names the deployment and the principal. Only the current controller can sign one."""
        sk = keyfile("secret"); body = dict(pin=self.pin, principal=self.id, nonce=secrets.token_hex(16))
        return dict(body=body, publicKey=sk.public_key().public_bytes_raw().hex(), signature=sk.sign(DOMAIN + canon(body)).hex())

    def ask(self, office):
        r = call(self.c["offices"][office], dict(op="reopen", **self.request())); check(r["ok"], office + ": " + str(r.get("reason"))); return r

    def worker(self, m, supplier):
        """A live worker already bound to this supplier, otherwise the next unused one."""
        for g in m["grants"]:
            if g["root"] == self.id and g["supplier"] == supplier and not g["revoked"] and g["until"] > self.now() + 60: return g["agent"], g
        used = {g["agent"] for g in m["grants"]}
        return next(self.a[k] for k in sorted(self.c["children"]) if self.a[k] not in used), None

    def serve(self, op, a):
        names = {v: k for k, v in self.a.items()}
        if op in ("registry", "steward"): return self.ask(op)
        if op == "rejoin":
            check(type(a["deposit"]) is int and 0 <= a["deposit"] <= self.c["policy"]["deposit"], "deposit above policy")
            if not self.me()["retired"]: return DONE
            return self.tx(self.name, "rejoin", self.id, a["deposit"], 0, 0)
        if op == "worker":
            return dict(worker=self.worker(self.state(), a["supplier"])[0])
        if op in ("grant", "consent"):
            m = self.state(); w, g = self.worker(m, a["supplier"])
            if g and (op == "grant" or g["accepted"]): return dict(DONE, worker=w)
            limit, until = (g["limit"], g["until"]) if g else (a["limit"], a["until"])
            check(type(limit) is int and limit <= self.c["policy"]["limit"] and until <= self.now() + 3600, "grant outside policy")
            return dict(self.tx(self.name if op == "grant" else names[w], "grant", self.id, w, a["supplier"], limit, until), worker=w)
        if op == "order":
            m = self.state(); w, g = self.worker(m, a["supplier"]); job = serial(self.pin, w, a["lot"], ZERO, a["supplier"])
            if any(j["id"] == job for j in m["jobs"]): return dict(DONE, job=job)
            check(g and g["accepted"] and a["lot"] in self.c["policy"]["lots"] and a["price"] <= g["limit"], "order outside policy")
            return dict(self.tx(names[w], "order", job, a["supplier"], a["price"], a["a"], a["b"], ZERO, a["lot"]), job=job)
        if op in ("consume", "refund", "hold"): return self.tx(self.name, op, a["job"])
        if op == "leave": return self.tx(self.name, "leave", self.id)
        if op == "withdraw": return self.tx(self.name, "withdraw", self.id, a["amount"])
        raise ValueError("unknown operation")

    def reopen(self, a):
        """Office duty. The ledger names the controller, the signature proves it asked."""
        body = a["body"]; pk = bytes.fromhex(a["publicKey"]); check(body["pin"] == self.pin and len(body["nonce"]) == 32)
        m = self.state(); p = next((p for p in m["people"] if p["id"] == body["principal"]), None); check(p is not None, "unknown principal")
        check(sha3(pk + b"\0").hex() == p["controller"], "not the controller")
        Ed25519PublicKey.from_public_bytes(pk).verify(bytes.fromhex(a["signature"]), DOMAIN + canon(body))
        if not p["retired"] or (self.name == "registry" and not p["joined"]) or (self.name == "steward" and p["approved"] and not p["joined"]): return DONE
        r = self.tx(self.name, "permit", p["id"]); check(r["success"], r["execution"]); return r

    def supply(self):
        faults = set(load("faults.json")) if Path("faults.json").exists() else set()
        while not Path("pause").exists():
            for j in self.state()["jobs"]:
                if j["supplier"] == self.id and j["state"] == 1 and j["owner"] + ":" + str(j["lot"]) not in faults:
                    r = self.tx(self.name, "deliver", j["id"], *witness(j["stage"], j["a"], j["b"])); check(r["success"], r["execution"])
            time.sleep(0.4)


def call(port, req, timeout=150):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("POST", "/", json.dumps(req), {"Content-Type": "application/json"}); return json.loads(conn.getresponse().read(65536))
    finally: conn.close()


def listen(party, port, handle):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0")); check(0 < n <= 65536); q = json.loads(self.rfile.read(n)); op = q.pop("op", None)
            try: out = {**handle(op, q), "ok": True}
            except Exception as e: out = dict(ok=False, reason=repr(e)[:300])
            note("request", op=op, ok=out["ok"], reason=out.get("reason"))
            body = json.dumps(out).encode(); self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
            try: self.wfile.write(body)
            except OSError: pass
    srv = http.server.HTTPServer(("127.0.0.1", port), H); srv.timeout = 0.5; Path("ready").touch()
    while not Path("pause").exists(): srv.handle_request()
    srv.server_close()


if __name__ == "__main__":
    verb = sys.argv[1]; p = Party()
    if verb == "supply": p.supply()
    elif verb == "office": listen(p, p.c["port"], lambda op, q: p.reopen(q) if op == "reopen" else check(False, "unknown"))
    elif verb == "signer": listen(p, p.c["port"], p.serve)
    elif verb == "market":
        from market25 import opportunity
        save("out.json", opportunity(p, load("in.json")))
    else:
        save("out.json", [(p.tx if verb == "tx" else p.hold)(q.get("key", p.name), q["op"], *q["args"]) for q in load("in.json")])
