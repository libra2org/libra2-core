"""ALink local gateway. Reads and proposals are public within this trusted stdio session."""
import os
from contextlib import closing
from pathlib import Path
import sqlite3
import time

from . import abft, native, wallet
from .codec import canonical, decode, digest

NAMES = ["link.discover", "agent.describe", "agent.resolve", "message.send", "message.list",
         "wallet.balance", "intent.prepare", "intent.status", "intent.cancel", "intent.commit",
         "receipt.get", "receipt.verify", "ledger.audit"]
PROTECTED = ["message.send", "message.list", "intent.cancel", "intent.commit"]


class RpcError(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code, self.message, self.data = code, message, data


def require(ok, message="Invalid parameters", code=-32602):
    if not ok:
        raise RpcError(code, message)


def initialize(path):
    """Create a private disposable lab. An existing directory must be empty."""
    root = Path(path)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or root.stat().st_mode & 0o077 or any(root.iterdir()):
        raise ValueError("use a fresh private state directory")
    agents = root / "agents"
    agents.mkdir(mode=0o700)
    public = {name: wallet.keypair(agents / (name + ".key")) for name in ("buyer", "supplier")}
    trust = {"scope": wallet.SCOPE, "agents": public, "wallet": wallet.keypair(root / "wallet.key"),
             "committee": abft.create_committee(root), "opening": wallet.INITIAL,
             "policy": wallet.POLICY, "nonce": os.urandom(32).hex()}
    pin = wallet.deployment(trust)
    with closing(sqlite3.connect(root/"ledger.sqlite3")) as db:
        db.executescript("""
           CREATE TABLE network (pin TEXT NOT NULL);
           CREATE TABLE messages (actor TEXT, rid TEXT, body BLOB, PRIMARY KEY(actor,rid));
           CREATE TABLE intents (id TEXT PRIMARY KEY, rid TEXT UNIQUE, terms BLOB, state TEXT,
                                 pending BLOB, receipt BLOB, height INTEGER UNIQUE);
           CREATE UNIQUE INDEX one_in_flight ON intents(state) WHERE state='LOCKED';
        """)
        db.execute("INSERT INTO network VALUES(?)", (pin,))
        db.commit()
    with (root/"trust.json").open("xb") as f:
        f.write(canonical(trust))
    return {"deployment": pin, "scope": wallet.SCOPE}


def _history(db, trust):
    rows = db.execute("SELECT id, receipt FROM intents WHERE state='LAB_COMMITTED' ORDER BY height")
    receipts = []
    for intent_id, blob in rows:
        receipt = decode(blob)
        require(receipt["statement"]["intent_id"] == intent_id, "Receipt index mismatch", -32008)
        receipts.append(receipt)
    return wallet.audit(trust, receipts)


def _locked(db):
    return db.execute("SELECT id, pending FROM intents WHERE state='LOCKED'").fetchone()


def _proof(trust, op, raw, now, actor=None):
    args = dict(raw)
    proof = args.pop("proof", None)
    if type(proof) is not dict or type(proof.get("actor")) is not str:
        raise RpcError(-32001, "Agent proof required")
    try:
        wallet.authenticate(trust, actor or proof["actor"], op, args, proof, now)
    except (ValueError, KeyError, TypeError):
        raise RpcError(-32001, "Invalid or expired agent proof") from None
    return args, proof


class Service:
    def __init__(self, root, *, node=None, relay=None, verifier=None, clock=time.time, voters=range(7)):
        self.root, self.clock = Path(root), clock
        if self.root.is_symlink() or self.root.stat().st_mode & 0o077:
            raise ValueError("unsafe state directory")
        self.trust = decode((self.root/"trust.json").read_bytes())
        self.pin = wallet.deployment(self.trust)
        self.verifier = verifier
        self.node, self.voters, self.relay = node, tuple(voters), relay
        if self.trust["policy"] != wallet.POLICY or self.trust["opening"] != wallet.INITIAL:
            raise ValueError("unsupported wallet policy")

    def call(self, method, params):
        try:
            require(type(method) is str and type(params) is dict)
            require(len(canonical(params)) <= 65536)
            if self.verifier and method == "native.verify":
                try:
                    return self.verifier.verify(params)
                except (OSError, KeyError, TypeError, ValueError, RecursionError):
                    raise RpcError(-32010, "No verified native execution. Keep unresolved.") from None
            if self.relay and method == "native.relay":
                args, _ = _proof(self.trust, method, params, int(self.clock()), "buyer")
                try:
                    return self.relay.submit(args)
                except (OSError, KeyError, TypeError, ValueError):
                    raise RpcError(-32010, "Outbox or endpoint check failed") from None
            if self.node and method in ("native.observe", "native.network"):
                require(set(params) == ({"tx_hash"} if method == "native.observe" else set()))
                try:
                    if method == "native.observe":
                        return native.observe(self.node, params["tx_hash"])
                    return native.network(self.node)
                except ValueError:
                    raise RpcError(-32010, "Invalid or unavailable chain-4 observation") from None
            require(method in NAMES, "Method unavailable", -32601)
            uri = (self.root/"ledger.sqlite3").resolve().as_uri() + "?mode=rw"
            with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
                db.execute("PRAGMA synchronous=FULL")
                db.execute("BEGIN IMMEDIATE")
                require(db.execute("SELECT pin FROM network").fetchall() == [(self.pin,)],
                        "Deployment mismatch", -32008)
                out = self._dispatch(db, method, params, int(self.clock()))
                db.commit()
                return out
        except RpcError:
            raise
        except (KeyError, ValueError, TypeError, OSError, sqlite3.Error, RecursionError):
            raise RpcError(-32008, "Cannot verify lab state. Reconcile before retrying.") from None

    def _dispatch(self, db, op, args, now):
        if op in ("link.discover", "agent.describe", "wallet.balance", "ledger.audit"):
            require(not args)
        if op == "link.discover":
            relay_ops = ["native.relay"] if self.relay else []
            verify_ops = ["native.verify"] if self.verifier else []
            return {"protocol": "ALink", "version": "0.1.0", "deployment": self.pin,
                    "profiles": ["AgentLink", "AssetLink"], "scope": wallet.SCOPE,
                    "methods": NAMES + relay_ops + verify_ops + (["native.network", "native.observe"] if self.node else []),
                    "proof_required": PROTECTED + relay_ops, "asset": "LAB", "native_finality": bool(self.verifier),
                    "receipt_scheme": abft.SCHEME, "consensus_target": "AgentBFT"}
        if op in ("agent.resolve", "agent.describe"):
            if op == "agent.resolve":
                require(set(args) == {"alias"} and type(args["alias"]) is str)
            alias = args.get("alias", "buyer")
            require(alias in self.trust["agents"], "Agent unknown", -32004)
            return {"alias": alias, "public_key": self.trust["agents"][alias],
                    "deployment": self.pin, "can_spend": alias == "buyer"}
        if op == "message.send":
            args, proof = _proof(self.trust, op, args, now)
            actor = proof["actor"]
            require(set(args) == {"text", "request_id", "recipient"} and
                    type(args["request_id"]) is str and wallet.ID.fullmatch(args["request_id"]) and
                    type(args["text"]) is str and 0 < len(args["text"].encode()) <= 1024 and
                    type(args["recipient"]) is str and args["recipient"] in self.trust["agents"]
                    and args["recipient"] != actor)
            mid = digest("ALink/message/v1", [self.pin, actor, args])
            prior = db.execute("SELECT body FROM messages WHERE actor=? AND rid=?",
                               (actor, args["request_id"])).fetchone()
            if prior:
                require(decode(prior[0])["id"] == mid, "Request ID conflict", -32003)
            else:
                msg = dict(id=mid, body=args, proof=proof, at=now)
                db.execute("INSERT INTO messages VALUES(?,?,?)",
                           (actor, args["request_id"], canonical(msg)))
            return {"message_id": mid, "status": "STORED"}
        if op == "message.list":
            args, proof = _proof(self.trust, op, args, now)
            require(not args)
            messages = []
            for row in db.execute("SELECT body FROM messages WHERE actor<>? ORDER BY rowid DESC LIMIT 32",
                                  (proof["actor"],)):
                message = decode(row[0])
                body, sig = message["body"], message["proof"]
                wallet.authenticate(self.trust, sig["actor"], "message.send", body, sig, message["at"])
                require(body["recipient"] == proof["actor"] and
                        message["id"] == digest("ALink/message/v1", [self.pin, sig["actor"], body]),
                        "Message mismatch", -32008)
                messages.append(message)
            return {"messages": messages}
        if op in ("wallet.balance", "ledger.audit"):
            history = _history(db, self.trust)
            pending = _locked(db)
            locked = 0
            if pending:
                step = decode(pending[1])
                wallet.check_authorization(self.trust, step)
                require(step["before"] == history["balances"] and step["parent"] == history["head"],
                        "Pending mismatch", -32008)
                locked = step["intent"]["amount"]
            if op == "ledger.audit":
                return {**history, "supply": sum(history["balances"].values()),
                        "pending": pending[0] if pending else None, "native_finality": False}
            b = history["balances"]["buyer"]
            return {"asset": "LAB", "settled": b, "locked": locked,
                    "policy_available": wallet.POLICY["max_total"] - (110-b) - locked,
                    "mandate": wallet.POLICY.copy(), "height": history["height"]}
        if op == "intent.prepare":
            try:
                intent = wallet.intent_for(self.trust, args, now+300)
            except ValueError:
                raise RpcError(-32002, "Outside wallet mandate") from None
            row = db.execute("SELECT id,terms FROM intents WHERE rid=?", (args["request_id"],)).fetchone()
            if row:
                prior = decode(row[1])
                require(all(prior[k] == v for k, v in args.items()), "Request ID conflict", -32003)
                return {"intent_id": row[0], "intent": prior}
            iid = digest("ALink/intent/v1", intent)
            db.execute("INSERT INTO intents(id,rid,terms,state) VALUES(?,?,?,'PREPARED')",
                       (iid, args["request_id"], canonical(intent)))
            return {"intent_id": iid, "intent": intent}

        if op in PROTECTED:
            args, proof = _proof(self.trust, op, args, now, "buyer")
        require(set(args) == {"intent_id"} and type(args["intent_id"]) is str
                and wallet.HEX.fullmatch(args["intent_id"]))
        iid = args["intent_id"]
        row = db.execute("SELECT terms,state,receipt FROM intents WHERE id=?", (iid,)).fetchone()
        require(row, "Unknown intent", -32004)
        intent, state, receipt = decode(row[0]), row[1], row[2]
        require(digest("ALink/intent/v1", intent) == iid, "Intent mismatch", -32008)
        if state == "PREPARED" and now >= intent["expires"]:
            state = "EXPIRED"
        if op == "intent.status":
            return {"intent_id": iid, "status": state}
        if op == "intent.cancel":
            require(state in ("PREPARED", "CANCELLED"), "Cannot cancel signed intent", -32005)
            db.execute("UPDATE intents SET state='CANCELLED' WHERE id=?", (iid,))
            return {"intent_id": iid, "status": "CANCELLED"}
        if state == "LAB_COMMITTED":
            _history(db, self.trust)
            if op == "receipt.verify":
                return {"valid": True, "scope": wallet.SCOPE, "native_finality": False}
            return decode(receipt)
        require(op == "intent.commit" and state in ("PREPARED", "LOCKED"),
                "No eligible commitment", -32005)
        if state == "PREPARED":
            require(not _locked(db), "Resolve existing signed intent first", -32006)
            h = _history(db, self.trust)
            try:
                step = wallet.authorize(self.root, self.trust, intent, proof, h["balances"],
                                        h["height"]+1, h["head"], now)
            except ValueError:
                raise RpcError(-32002, "Authorization or budget refused") from None
            db.execute("UPDATE intents SET state='LOCKED',pending=?,height=? WHERE id=?",
                       (canonical(step), step["height"], iid))
            # The durable wallet outbox always precedes any vote or delivery.
            db.commit()
            db.execute("BEGIN IMMEDIATE")
        return self._finish(db, iid)

    def _finish(self, db, iid):
        h = _history(db, self.trust)
        state, blob, receipt = db.execute(
            "SELECT state,pending,receipt FROM intents WHERE id=?", (iid,)).fetchone()
        if state == "LAB_COMMITTED":
            return decode(receipt)
        require(state == "LOCKED", "Invalid outbox state", -32008)
        step = decode(blob)
        wallet.check_authorization(self.trust, step)
        require(step["before"] == h["balances"] and step["parent"] == h["head"]
                and step["height"] == h["height"]+1 and step["intent_id"] == iid
                and abft.load_committee(self.root) == self.trust["committee"],
                "Invalid signed outbox", -32008)
        try:
            available = abft.available(self.root, self.trust["committee"], self.voters)
            cert = abft.certify(self.root, step, available)
        except ValueError:
            raise RpcError(-32006, "Pending quorum. Retry the same intent only.") from None
        result = {"status": "LAB_COMMITTED", "statement": step, "certificate": cert}
        require(wallet.verify_receipt(self.trust, result), "Invalid lab receipt", -32008)
        db.execute("UPDATE intents SET state='LAB_COMMITTED',receipt=?,pending=NULL WHERE id=?",
                   (canonical(result), iid))
        return result
