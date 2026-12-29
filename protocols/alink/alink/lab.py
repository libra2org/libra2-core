"""Disposable ALink 0.2.0 endpoint. LAB receipts have no native finality."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
import time

from . import wallet
from .codec import canonical, decode
from .service import Service, initialize, require
from .v2 import BACKEND, READ, Gateway, _fields, _page, http_server, stdio


def init(root):
    result = initialize(root)
    extra = {name: wallet.keypair(root / "agents" / (name + ".key"))
             for name in ("planner", "auditor")}
    with (root / "public-v2.json").open("xb") as f:
        f.write(canonical(extra))
    gateway(root)
    return result


def gateway(root, *, clock=time.time, voters=range(7), node=None, relay=None, verifier=None):
    """Only the trusted supervisor may supply configured native adapters."""
    svc = Service(root, clock=clock, voters=voters, node=node, relay=relay, verifier=verifier)
    lab = Lab(svc)
    extras = decode((root / "public-v2.json").read_bytes())
    _fields(extras, "planner", "auditor")
    agents = {**svc.trust["agents"], **extras}
    methods = {op for op in BACKEND if not op.startswith("native.")}
    methods.update(op for op in svc.call("link.discover", {})["methods"] if op.startswith("native."))
    handlers = {op: lab.bind(op) for op in methods}
    # A planner can quote its own work and inspect a proposed payment.
    # It cannot accept orders, impersonate an agent, grant or redeem authority.
    permissions = {
        "buyer": READ | {"message.send", "message.ack", "service.quote", "service.accept"} | methods,
        "planner": READ | {"wallet.balance", "wallet.mandate", "service.quote", "intent.simulate",
                           "intent.prepare", "receipt.get", "receipt.verify"},
        "supplier": READ | {"message.send", "message.ack", "service.publish",
                            "service.decline", "service.deliver"},
        "auditor": READ | {"service.verify"},
    }
    return Gateway(root, svc.pin, agents, handlers, permissions=permissions,
                   verifiers={"auditor"}, clock=clock)


class Lab:
    def __init__(self, svc):
        self.service = svc
        self.path = svc.root / "ledger.sqlite3"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS approvals(id TEXT PRIMARY KEY, proof BLOB)")

    def bind(self, op):
        return lambda actor, args: self.call(actor, op, args)

    def _terms(self, actor, quote_id):
        # Only an independently verified, accepted quote can become a LAB purchase.
        with closing(sqlite3.connect(self.service.root / "alink-v2.sqlite")) as db:
            order = db.execute("SELECT buyer,terms,status,verifier FROM orders WHERE id=?",
                               (quote_id,)).fetchone()
        require(order and order[0] == actor, "No such quote", -32004)
        q = decode(order[1])
        require(q["quote_id"] == quote_id and q["provider"] == "supplier"
                and q["buyer"] == actor and q["category"] == "layout",
                "Outside lab mandate", -32002)
        return ({"recipient": q["provider"], "purpose": q["category"],
                 "amount": q["price"], "request_id": quote_id},
                order[2:] == ("VERIFIED", "auditor"))

    def call(self, actor, op, a):
        svc = self.service
        if op in ("intent.prepare", "intent.simulate"):
            _fields(a, "quote_id")
            terms, verified = self._terms(actor, a["quote_id"])
            if op == "intent.simulate" or actor == "planner":
                funds = svc.call("wallet.balance", {})["policy_available"]
                return {"terms": terms, "authorized": False, "verified": verified,
                        "affordable": terms["amount"] <= min(svc.trust["policy"]["max_each"], funds)}
            require(verified, "No independent service verification", -32005)
            return svc.call(op, terms)

        if op in ("wallet.describe", "wallet.mandate", "wallet.exposure", "wallet.obligations"):
            _fields(a)
            if op == "wallet.describe":
                return {"asset": "LAB", "owner": "buyer", "scope": wallet.SCOPE,
                        "deployment": svc.pin, "native_finality": False}
            if op == "wallet.mandate":
                return {"mandate": svc.trust["policy"]}
            b = svc.call("wallet.balance", {})
            if op == "wallet.exposure":
                return {"asset": b["asset"], "locked": b["locked"],
                        "policy_available": b["policy_available"]}
            h = svc.call("ledger.audit", {})
            return {"pending": h["pending"], "locked": b["locked"]}

        if op in ("consensus.status", "consensus.epoch", "consensus.committee", "consensus.finality"):
            _fields(a)
            h = svc.call("ledger.audit", {})
            return {"scope": wallet.SCOPE, "native_finality": False, "epoch": None,
                    "committee": svc.trust["committee"], "head": h["head"], "height": h["height"]}

        if op in ("intent.status", "settlement.status", "intent.reconcile"):
            status = svc.call("intent.status", a)
            if status["status"] == "LAB_COMMITTED":
                svc.call("receipt.verify", a)
            elif status["status"] == "PREPARED":
                with closing(sqlite3.connect(self.path)) as db:
                    row = db.execute("SELECT proof FROM approvals WHERE id=?", (a["intent_id"],)).fetchone()
                if row:
                    proof = decode(row[0])
                    if int(svc.clock()) < proof["expires"]:
                        wallet.authenticate(svc.trust, "buyer", "intent.commit", a, proof, int(svc.clock()))
                        status["status"] = "AUTHORIZED"
            return {**status, "native_finality": False, "scope": wallet.SCOPE}

        if op == "receipt.subscribe":
            _fields(a, "cursor")
            cursor = a["cursor"]
            _page(cursor)
            h = svc.call("ledger.audit", {})
            require(cursor <= h["height"])
            with closing(sqlite3.connect(self.path)) as db:
                events = [dict(height=n, intent_id=i) for n,i in db.execute(
                    "SELECT height,id FROM intents WHERE height>? AND height<=? "
                    "AND state='LAB_COMMITTED' ORDER BY height LIMIT 16", (cursor, h["height"]))]
            return {"events": events, "cursor": events[-1]["height"] if events else cursor}

        if op in ("intent.authorize", "intent.commit"):
            require(actor == "buyer", "Owner required", -32001)
            _fields(a, "intent_id", *(["proof"] if op == "intent.authorize" else []))
            selector = {"intent_id": a["intent_id"]}
            state = svc.call("intent.status", selector)["status"]
            if state == "LAB_COMMITTED":
                if op == "intent.authorize":
                    return {**selector, "status": state}
                return svc.call("receipt.get", selector)
            require(state in ("PREPARED", "LOCKED"), "Ineligible commitment", -32005)
            with closing(sqlite3.connect(self.path)) as db, db:
                row = db.execute("SELECT terms FROM intents WHERE id=?", (a["intent_id"],)).fetchone()
                intent = decode(row[0])
                terms, verified = self._terms(actor, intent["request_id"])
                require(verified and all(intent[k] == v for k,v in terms.items()), "Quote mismatch", -32008)
                if op == "intent.authorize":
                    try:
                        wallet.authenticate(svc.trust, actor, "intent.commit", selector,
                                            a["proof"], int(svc.clock()))
                    except (ValueError, TypeError):
                        require(False, "Typed buyer authorization required", -32001)
                    db.execute("INSERT OR REPLACE INTO approvals VALUES(?,?)",
                               (a["intent_id"], canonical(a["proof"])))
                    return {**selector, "status": "AUTHORIZED", "expires": a["proof"]["expires"]}
                grant = db.execute("SELECT proof FROM approvals WHERE id=?", (a["intent_id"],)).fetchone()
                require(grant, "Authorization required", -32001)
            return svc.call("intent.commit", {**selector, "proof": decode(grant[0])})
        return svc.call(op, a)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "stdio", "http"))
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--node", help="Optional trusted loopback chain-4 REST endpoint")
    args = parser.parse_args()
    os.umask(0o077)
    if args.action == "init":
        print(canonical(init(args.state)).decode())
        return
    g = gateway(args.state, node=args.node)
    if args.action == "stdio":
        stdio(g, sys.stdin.buffer, sys.stdout.buffer)
    else:
        with http_server(g, args.port) as server:
            print(canonical({"port": server.server_port}).decode(), flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
