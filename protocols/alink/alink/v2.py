"""ALink v0.2.0 authenticated JSON-RPC, durable AgentLink and AssetLink bindings.

Gateway identity is a trusted local process. Every client request additionally
requires a deployment-scoped agent signature. No signing keys enter Gateway.
"""
from contextlib import closing
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import re
import secrets
import sqlite3
import time

from .codec import canonical, decode, digest
from .service import RpcError, require
from .wallet import HEX, ID, _check, _sign

VERSION = "0.2.0"
DOMAIN = "ALink/request/v2"
LIMIT = 65536
MAX_REPLY = 262144
MAX_PRICE = 2**53 - 1
MAX_ITEM = 4096
READ = {
    "link.discover", "link.negotiate", "link.capabilities", "link.health",
    "agent.describe", "agent.resolve", "agent.authenticate", "agent.capabilities",
    "agent.status", "message.list", "message.subscribe", "service.discover", "service.list",
}
WRITES = {
    "message.send", "message.ack", "service.publish", "service.quote", "service.accept",
    "service.decline", "service.deliver", "service.verify",
}
# Trusted host callbacks only. Never resolve a user-supplied symbol or URL.
BACKEND = {
    "wallet.describe", "wallet.balance", "wallet.mandate", "wallet.exposure",
    "wallet.obligations", "intent.prepare", "intent.simulate", "intent.authorize",
    "intent.commit", "intent.cancel", "intent.status", "intent.reconcile",
    "settlement.status", "receipt.get", "receipt.verify", "receipt.subscribe",
    "ledger.audit", "consensus.status", "consensus.epoch", "consensus.committee",
    "consensus.finality", "native.network", "native.observe", "native.relay", "native.verify",
}
RESTRICTED = {"intent.authorize", "intent.commit", "intent.cancel", "intent.reconcile", "native.relay"}
ID_FIELDS = {"actor", "alias", "recipient", "request_id", "category"}
HASH_FIELDS = {"quote_id", "offer_id", "message_id"}


def _fields(data, *names):
    require(type(data) is dict and data.keys() == set(names))
    for name, value in data.items():
        if name in ID_FIELDS:
            require(type(value) is str and ID.fullmatch(value))
        if name in HASH_FIELDS:
            require(type(value) is str and HEX.fullmatch(value))


def _page(cursor):
    require(type(cursor) is int and cursor >= 0)


def _item(obj):
    require(type(obj) is dict and len(canonical(obj)) <= MAX_ITEM)


def _error(rid, code, message):
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


class Client:
    """Typed request signer for local stdio/HTTP or an in-process gateway."""
    def __init__(self, actor, key, deployment, send, *, clock=time.time):
        self.actor, self.key, self.deployment = actor, Path(key), deployment
        if self.key.is_symlink() or self.key.stat().st_mode & 0o077:
            raise ValueError("private key access")
        self.public = Ed25519PrivateKey.from_private_bytes(
            self.key.read_bytes()).public_key().public_bytes_raw().hex()
        self.send, self.clock = send, clock

    def request(self, method, params=None):
        rid = secrets.token_hex(16)
        body = {"jsonrpc": "2.0", "id": rid, "method": method,
                "params": {} if params is None else params}
        auth = {"actor": self.actor, "deployment": self.deployment,
                "version": VERSION, "expires": int(self.clock()) + 60}
        body["auth"] = auth
        sig = _sign(self.key, self.public, [DOMAIN, body])
        return dict(body, signature=sig)

    def call(self, method, params=None):
        req = self.request(method, params)
        res = self.send(req)
        require(res.get("id") == req["id"] and res.get("jsonrpc") == "2.0",
                "Correlation failure", -32010)
        if "error" in res:
            raise RpcError(res["error"]["code"], res["error"]["message"])
        _fields(res, "jsonrpc", "id", "result")
        require(type(res["result"]) is dict)
        return res["result"]


class Gateway:
    """SQLite inbox and marketplace. External effects live behind named handlers.

    Handler signature: handler(authenticated_actor, params) -> JSON object.
    Handlers own their ACLs, validation, evidence, idempotency and persistence.
    """
    def __init__(self, state, deployment, agents, handlers=None, *,
                 readers=(), verifiers=(), permissions=None, clock=time.time):
        root = Path(state)
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = root / "alink-v2.sqlite"
        if root.is_symlink() or root.stat().st_mode & 0o077 or self.path.is_symlink():
            raise ValueError("private state directory required")
        self.deployment, self.agents = deployment, dict(agents)
        self.handlers, self.clock = dict(handlers or {}), clock
        self.permissions = {k: frozenset(v) for k,v in (permissions or {}).items()}
        self.readers, self.verifiers = frozenset(readers), frozenset(verifiers)
        if not (type(deployment) is str and 1 <= len(deployment) <= 256
                and 1 <= len(agents) <= 128
                and len(set(agents.values())) == len(agents)
                and all(ID.fullmatch(k) and HEX.fullmatch(v) for k, v in agents.items())
                and self.handlers.keys() <= BACKEND and all(map(callable, self.handlers.values()))
                and self.readers | self.verifiers | self.permissions.keys() <= self.agents.keys()
                and self.readers.isdisjoint(self.verifiers)):
            raise ValueError("invalid deployment registry")
        pin = digest("ALink/registry/v2", [deployment, agents, sorted(self.readers), sorted(self.verifiers),
            {k: sorted(v) for k,v in self.permissions.items()}])
        with closing(self._db()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS registry (id INTEGER PRIMARY KEY, pin TEXT);
                CREATE TABLE IF NOT EXISTS seen (
                    actor TEXT, nonce TEXT, expires INTEGER, PRIMARY KEY(actor,nonce));
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY, actor TEXT, rid TEXT, recipient TEXT,
                    request BLOB, ack INTEGER DEFAULT 0, UNIQUE(actor,rid));
                CREATE TABLE IF NOT EXISTS offers (
                    id TEXT PRIMARY KEY, provider TEXT, category TEXT, rid TEXT, price INTEGER,
                    expires INTEGER, UNIQUE(provider,rid));
                CREATE TABLE IF NOT EXISTS orders (
                    id TEXT PRIMARY KEY, buyer TEXT, provider TEXT, rid TEXT, terms BLOB,
                    status TEXT, artifact BLOB, verifier TEXT, UNIQUE(buyer,rid));
            """)
            db.execute("INSERT OR IGNORE INTO registry VALUES(1,?)", (pin,))
            if db.execute("SELECT * FROM registry").fetchall() != [(1, pin)]:
                raise ValueError("deployment registry mismatch")

    def _db(self):
        db = sqlite3.connect(self.path, timeout=3)
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _methods(self, actor):
        names = READ | self.handlers.keys()
        if actor in self.readers:
            names = names - RESTRICTED - {"intent.prepare"}
        else:
            names = (names | WRITES) - (set() if actor in self.verifiers else {"service.verify"})
        return sorted(names & self.permissions.get(actor, names))

    def _authenticate(self, db, request, now):
        _fields(request, "jsonrpc", "id", "auth", "method", "params", "signature")
        body = dict(request)
        sig = body.pop("signature")
        auth = body["auth"]
        _fields(auth, "actor", "version", "deployment", "expires")
        actor, expires = auth["actor"], auth["expires"]
        require(body["jsonrpc"] == "2.0" and type(body["method"]) is str
                and type(body["params"]) is dict and re.fullmatch("[0-9a-f]{32}", body["id"]))
        require(auth["version"] == VERSION and auth["deployment"] == self.deployment
                and actor in self.agents and type(expires) is int and now < expires <= now + 90,
                "Invalid credential or expiry", -32001)
        try:
            _check(self.agents[actor], [DOMAIN, body], sig)
        except ValueError:
            raise RpcError(-32001, "Invalid request signature") from None
        db.execute("DELETE FROM seen WHERE expires<=?", (now,))
        require(db.execute("SELECT COUNT(*) FROM seen WHERE actor=?", (actor,)).fetchone()[0] < 4096,
                "Request capacity exceeded", -32006)
        added = db.execute("INSERT OR IGNORE INTO seen VALUES(?,?,?)", (actor, body["id"], expires))
        require(added.rowcount, "Request replay", -32003)
        return actor

    def handle(self, request):
        rid = None
        try:
            require(type(request) is dict and len(canonical(request)) <= LIMIT)
            require(type(request.get("id")) is str and len(request["id"]) == 32)
            rid = request["id"]
            now = int(self.clock())
            with closing(self._db()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                actor = self._authenticate(db, request, now)
                db.commit()  # Even rejected calls consume their envelope nonce.
                method, args = request["method"], request["params"]
                require(method in self._methods(actor), "Method unavailable", -32601)
                if method in self.handlers:
                    result = self.handlers[method](actor, args)
                else:
                    db.execute("BEGIN IMMEDIATE")
                    result = self._dispatch(db, request, actor, method, args, now)
                reply = {"jsonrpc": "2.0", "id": rid, "result": result}
                require(type(result) is dict and len(canonical(reply)) <= MAX_REPLY,
                        "Invalid backend reply", -32010)
                return reply
        except RpcError as e:
            return _error(rid, e.code, e.message)
        except Exception:
            # Adapter exceptions may contain local paths or private state.
            return _error(rid, -32010, "State unavailable. Preserve uncertain obligations.")

    def _dispatch(self, db, request, actor, op, args, now):
        if op.startswith("link."):
            if op == "link.negotiate":
                _fields(args, "versions")
                require(type(args["versions"]) is list and VERSION in args["versions"],
                        "No compatible protocol", -32004)
            else:
                _fields(args)
            if op == "link.health":
                return {"status": "READY", "version": VERSION}
            profiles = ["AgentLink"] + (["AssetLink"] if self.handlers.keys() & set(self._methods(actor)) else [])
            return {"protocol": "ALink", "version": VERSION, "deployment": self.deployment,
                    "profiles": profiles, "methods": self._methods(actor)}
        if op.startswith("agent."):
            _fields(args, *(["alias"] if op == "agent.resolve" else []))
            name = args.get("alias", actor)
            require(name in self.agents, "Unknown agent", -32004)
            return {"alias": name, "public_key": self.agents[name], "deployment": self.deployment,
                    "status": "ADMITTED", "methods": self._methods(name)}
        if op.startswith("message."):
            return self._message(db, actor, op, args, request)
        return self._service(db, actor, op, args, now)

    def _message(self, db, actor, op, a, request):
        if op == "message.send":
            _fields(a, "recipient", "text", "request_id")
            recipient = a["recipient"]
            require(recipient in self.agents and recipient != actor and type(a["text"]) is str
                    and 0 < len(a["text"].encode()) <= 1024)
            mid = digest("ALink/message/v2", [self.deployment, actor, a])
            db.execute("INSERT OR IGNORE INTO messages(id,actor,rid,recipient,request) VALUES(?,?,?,?,?)",
                       (mid, actor, a["request_id"], recipient, canonical(request)))
            require(db.execute("SELECT 1 FROM messages WHERE id=?", (mid,)).fetchone(),
                    "Conflicting message", -32003)
            return {"message_id": mid, "status": "STORED"}
        if op == "message.ack":
            _fields(a, "message_id")
            require(db.execute("UPDATE messages SET ack=1 WHERE id=? AND recipient=?",
                               (a["message_id"], actor)).rowcount, "No message", -32004)
            return {"message_id": a["message_id"], "status": "ACK"}
        _fields(a, *(["cursor"] if op == "message.subscribe" else []))
        cursor = a.get("cursor", 0)
        _page(cursor)
        messages = []
        for cursor, mid, sender, blob, ack in db.execute(
                "SELECT rowid,id,actor,request,ack FROM messages WHERE recipient=? AND rowid>? ORDER BY rowid LIMIT 16",
                (actor, cursor)):
            signed = decode(blob)
            body = dict(signed)
            signature = body.pop("signature")
            _check(self.agents[sender], [DOMAIN, body], signature)
            require(body["auth"]["actor"] == sender and body["auth"]["deployment"] == self.deployment
                    and body["method"] == "message.send" and body["params"]["recipient"] == actor
                    and mid == digest("ALink/message/v2", [self.deployment, sender, body["params"]]),
                    "Message mismatch", -32008)
            messages.append({"message_id": mid, "request": signed, "ack": bool(ack)})
        return {"messages": messages, "cursor": cursor}

    def _service(self, db, actor, op, a, now):
        if op == "service.publish":
            _fields(a, "request_id", "category", "price", "expires")
            require(type(a["price"]) is int and 0 < a["price"] <= MAX_PRICE
                    and type(a["expires"]) is int and now < a["expires"] <= now + 86400)
            oid = digest("ALink/offer/v2", [self.deployment, actor, a])
            db.execute("INSERT OR IGNORE INTO offers VALUES(?,?,?,?,?,?)",
                       (oid, actor, a["category"], a["request_id"], a["price"], a["expires"]))
            require(db.execute("SELECT 1 FROM offers WHERE id=?", (oid,)).fetchone(),
                    "Conflicting offer", -32003)
            return {"offer_id": oid}
        if op == "service.discover":
            _fields(a, "category")
            rows = db.execute("SELECT id,provider,price,expires FROM offers WHERE category=? AND expires>? "
                              "ORDER BY price,id LIMIT 64", (a["category"], now))
            return {"offers": [dict(offer_id=i, provider=p, price=v, expires=t, category=a["category"])
                               for i,p,v,t in rows]}
        if op == "service.quote":
            _fields(a, "offer_id", "request_id", "job")
            _item(a["job"])
            row = db.execute("SELECT provider,category,price,expires FROM offers WHERE id=?",
                             (a["offer_id"],)).fetchone()
            require(row and row[0] != actor and now < row[3], "Offer unavailable", -32004)
            qid = digest("ALink/quote/v2", [self.deployment, actor, a])
            terms = dict(quote_id=qid, provider=row[0], category=row[1], price=row[2],
                         expires=row[3], offer_id=a["offer_id"], buyer=actor, job=a["job"])
            db.execute("INSERT OR IGNORE INTO orders VALUES(?,?,?,?,?,'QUOTED',NULL,NULL)",
                       (qid, actor, row[0], a["request_id"], canonical(terms)))
            require(db.execute("SELECT 1 FROM orders WHERE id=?", (qid,)).fetchone(),
                    "Conflicting order", -32003)
            return terms
        if op == "service.list":
            _fields(a, *(["cursor"] if a else []))
            cursor = a.get("cursor", 0)
            _page(cursor)
            rows = db.execute("SELECT rowid,terms,status,artifact,verifier FROM orders "
                              "WHERE (buyer=? OR provider=? OR ?) AND (?=0 OR rowid<?) "
                              "ORDER BY rowid DESC LIMIT 16",
                              (actor, actor, actor in self.verifiers, cursor, cursor)).fetchall()
            orders = [dict(decode(t), status=s, artifact=decode(blob) if blob else None, verifier=v)
                      for _, t, s, blob, v in rows]
            return {"orders": orders, "cursor": rows[-1][0] if len(rows) == 16 else None}
        extra = {"service.verify": ["valid"], "service.deliver": ["artifact"]}.get(op, [])
        _fields(a, "quote_id", *extra)
        qid = a["quote_id"]
        row = db.execute("SELECT terms,status,artifact,verifier FROM orders WHERE id=?", (qid,)).fetchone()
        require(row, "Order unavailable", -32004)
        terms, state, artifact, verifier = decode(row[0]), *row[1:]
        buyer, provider = terms["buyer"], terms["provider"]
        if op == "service.accept":
            allowed = actor == buyer and state in ("QUOTED", "ACCEPTED") and now < terms["expires"]
            target = "ACCEPTED"
        elif op == "service.decline":
            allowed = actor == provider and state in ("QUOTED", "ACCEPTED", "DECLINED")
            target = "DECLINED"
        elif op == "service.deliver":
            _item(a["artifact"])
            new = canonical(a["artifact"])
            allowed = actor == provider and state in ("ACCEPTED", "DELIVERED") and artifact in (None, new)
            target, artifact = "DELIVERED", new
        else:
            require(op == "service.verify" and type(a["valid"]) is bool)
            target = "VERIFIED" if a["valid"] else "REJECTED"
            allowed = (actor not in (buyer, provider) and actor in self.verifiers
                       and state in ("DELIVERED", target) and verifier in (None, actor))
            verifier = actor
        require(allowed, "Role or state refused", -32005)
        db.execute("UPDATE orders SET status=?,artifact=?,verifier=? WHERE id=?",
                   (target, artifact, verifier, qid))
        return {"quote_id": qid, "status": target}


def exchange(gateway, raw):
    if len(raw) > LIMIT:
        return _error(None, -32600, "Request too large")
    try:
        return gateway.handle(decode(raw))
    except (ValueError, RecursionError):
        return _error(None, -32700, "Invalid JSON")


def stdio(gateway, source, sink):
    while line := source.readline(LIMIT + 1):
        reply = exchange(gateway, line) if line.endswith(b"\n") else _error(None, -32600, "Invalid frame")
        while line and not line.endswith(b"\n"):
            line = source.readline(LIMIT + 1)
        sink.write(canonical(reply) + b"\n")
        sink.flush()


def http_server(gateway, port=0):
    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, *args):
            pass

        def do_POST(self):
            lengths = self.headers.get_all("Content-Length", [])
            if (self.path != "/alink" or self.headers.get("Transfer-Encoding") is not None
                    or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,5}", lengths[0])
                    or int(lengths[0]) > LIMIT or self.headers.get_content_type() != "application/json"):
                self.send_error(400)
                return
            payload = canonical(exchange(gateway, self.rfile.read(int(lengths[0]))))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return HTTPServer(("127.0.0.1", port), Handler)


def http_send(port):
    def send(req):
        with closing(HTTPConnection("127.0.0.1", port, timeout=15)) as conn:
            conn.request("POST", "/alink", canonical(req), {"Content-Type": "application/json"})
            r = conn.getresponse()
            require(r.status == 200, "Transport unavailable", -32010)
            data = r.read(MAX_REPLY + 1)
            require(len(data) <= MAX_REPLY, "Reply too large", -32010)
            return decode(data)
    return send
