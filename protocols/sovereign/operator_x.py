"""Single-role child. Each instance has a private working directory and pipes.
There is no RPC command for arbitrary bytes, shell access or key export.
"""

from pathlib import Path
import json
import os
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "alink"))
from alink.v2 import Client, Gateway, http_send, http_server
from alink.wallet import keypair, _check, _sign
from services import digest, SERVICES, compute, verify, consume, demand

ROLE = sys.argv[1]
DIR = Path.cwd()
KEY = DIR / "identity"
COST = {"B": (900000, 800000, 900000), "C": (950000, 900000, 750000)}
DOMAIN = "Libra2/X/purchase/1"


def native(command, *args, body=None):
    result = subprocess.run(
        [os.environ["WALLET"], command, DIR, *args],
        input=json.dumps(body).encode(),
        capture_output=True,
        timeout=25,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode()[-320:])
    return json.loads(result.stdout.splitlines()[-1])


def database():
    db = sqlite3.connect("records.db")
    db.execute("PRAGMA synchronous=FULL")
    db.execute(
        "CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
    return db


def persist(item, value):
    with database() as db:
        payload = json.dumps(value, sort_keys=True)
        added = db.execute(
            "INSERT OR IGNORE INTO records VALUES (?,?)", (item, payload)
        ).rowcount
        assert db.execute(
            "SELECT value FROM records WHERE id=?", (item,)
        ).fetchone() == (payload,)
        return added == 1


def record(item):
    with database() as db:
        row = db.execute("SELECT value FROM records WHERE id=?", (item,)).fetchone()
        return json.loads(row[0]) if row else None


def gateway():
    def recovery(actor, args):
        import re

        assert actor in ("F", "G") and set(args) == {"intent_id"}
        assert re.fullmatch("[0-9a-f]{64}", args["intent_id"])
        return record(args["intent_id"]) or {"status": "UNKNOWN"}

    def receipt(actor, args):
        packet = recovery(actor, args)
        return record("receipt-" + args["intent_id"]) or {
            "status": "UNRESOLVED" if "signed" in packet else "UNKNOWN"
        }

    handlers = {"intent.status": recovery, "receipt.get": receipt}
    provider = [
        "link.discover",
        "service.publish",
        "service.list",
        "service.deliver",
        "service.decline",
    ]
    permissions = {
        "A": [
            "link.discover",
            "service.discover",
            "service.quote",
            "service.accept",
            "service.list",
        ],
        "B": provider,
        "C": provider,
        "D": ["link.discover", "service.list", "service.verify"],
        "wallet": [],
        "consumer": [],
        "E": [],
        "F": ["link.discover", "intent.status", "receipt.get"],
        "G": ["link.discover", "intent.status", "receipt.get"],
    }
    server = http_server(
        Gateway(
            DIR,
            pin,
            roster,
            handlers,
            readers=["F", "G"],
            verifiers=["D"],
            permissions=permissions,
        )
    )
    import threading

    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_port


def signed(payload):
    return _sign(KEY, roster[ROLE], [DOMAIN, pin, ROLE, payload])


def evidence(bundle):
    terms = bundle["terms"]
    vendor = terms["provider"]
    service = terms["category"]
    index = terms["job"]["index"]
    assert (
        type(index) is int and 1 <= index <= 6 and service == SERVICES[(index - 1) % 3]
    )
    assert vendor in COST and service in SERVICES and terms["buyer"] == "A"
    assert terms["status"] == "DELIVERED" and terms["job"] == demand(
        terms["job"]["index"]
    )
    assert terms["price"] == COST[vendor][SERVICES.index(service)]
    assert verify(service, terms["job"], terms["artifact"])
    for role in ("A", vendor, "D"):
        _check(roster[role], [DOMAIN, pin, role, terms], bundle["signatures"][role])
    return dict(
        id=digest([DOMAIN, pin, terms["job"]["index"]]),
        provider=["", "B", "C"].index(vendor),
        service=service,
        amount=terms["price"],
        artifact=digest(terms),
        value=30000000,
        ttl=3 if terms["job"]["index"] == 5 else 220,
    )


def verify_final(bundle, receipt):
    req = evidence(bundle)
    for k in ("id", "service", "provider", "amount", "artifact"):
        assert receipt[k] == req[k]
    assert receipt["status"] == "FINALIZED" and receipt["success"] is True


def process(op, *args):
    global roster, pin, client, waypoint
    if op == "join":
        pin, roster, waypoint = args
        return gateway() if ROLE == "E" else ROLE
    if op == "connect":
        client = Client(ROLE, KEY, pin, http_send(args[0]))
        assert client.call("link.discover")["deployment"] == pin
        return ROLE
    if ROLE == "E" and op == "receipt":
        receipt = args[0]
        return persist("receipt-" + receipt["id"], receipt)
    if ROLE == "F" and op == "establish":
        ident = args[0]
        packet = client.call("intent.status", {"intent_id": ident})
        tx = packet["signed"]["tx_hash"]
        claim = client.call("receipt.get", {"intent_id": ident})
        # E is a rendezvous only. F carries its own trust pins and
        # independently verifies the proof, without access to the network.
        proof = native("offline", pin, waypoint, tx, ident)
        verify_final(packet["bundle"], proof)
        assert all(
            proof[k] == claim[k]
            for k in ("id", "version", "principal", "gas", "tx_hash")
        )
        return {"version": proof["version"], "action": "APPLY_ONCE", "id": ident}
    if ROLE == "E" and op == "register":
        proof, recorded = args
        assert evidence(proof) == recorded["intent"]
        return persist(recorded["id"], {"signed": recorded, "bundle": proof})
    if ROLE in COST:
        if op == "publish":
            return [
                client.call(
                    "service.publish",
                    dict(
                        category=s,
                        price=price,
                        expires=int(time.time()) + 1800,
                        request_id=s,
                    ),
                )
                for s, price in zip(SERVICES, COST[ROLE])
            ]
        if op == "work":
            orders = client.call("service.list")["orders"]
            t = next(
                x
                for x in orders
                if x["quote_id"] == args[0] and x["status"] == "ACCEPTED"
            )
            if t["price"] < 600000 or t["job"]["index"] < 0:
                return client.call("service.decline", {"quote_id": t["quote_id"]})
            out = compute(t["category"], t["job"])
            client.call("service.deliver", {"quote_id": t["quote_id"], "artifact": out})
            t.update(status="DELIVERED", artifact=out)
            return signed(t)
    if ROLE == "A" and op == "shop":
        n, service = args
        offers = client.call("service.discover", {"category": service})["offers"]
        job = demand(n)
        quotes = [
            client.call(
                "service.quote",
                dict(
                    offer_id=o["offer_id"], job=job, request_id=f"{n}-{o['provider']}"
                ),
            )
            for o in offers
            if o["provider"] in COST
        ]
        best = min(quotes, key=lambda q: (q["price"], q["provider"]))
        # The fixture supplies a lower local opportunity cost on spare capacity.
        local_cost = 500000 if n < 0 else 30000000
        if best["price"] + 20150000 >= local_cost:
            return {"local": compute(service, job)}
        client.call("service.accept", {"quote_id": best["quote_id"]})
        return {"selected": best, "prices": {q["provider"]: q["price"] for q in quotes}}
    if ROLE in ("A", "D") and op == "inspect":
        qid = args[0]
        t = next(
            x for x in client.call("service.list")["orders"] if x["quote_id"] == qid
        )
        assert t["status"] == "DELIVERED"
        valid = verify(t["category"], t["job"], t["artifact"])
        if ROLE == "D":
            client.call("service.verify", {"quote_id": qid, "valid": valid})
        assert valid
        return [t, signed(t)]
    if ROLE == "wallet":
        if op == "reserve":
            assert time.time() < args[0]["terms"]["expires"]
            return native("sign", body=evidence(args[0]))
        if op in ("init", "status", "reconcile", "submit", "cancel", "retry", "charge"):
            return native(op, *args)
    if ROLE in ("F", "G") and op == "recover":
        packet = client.call("intent.status", {"intent_id": args[0]})
        assert packet["signed"]["intent"] == evidence(packet["bundle"])
        assert args[0] == packet["signed"]["id"]
        if ROLE == "F":
            return {
                "id": args[0],
                "tx_hash": packet["signed"]["tx_hash"],
                "action": "CHECK_PROOF",
            }
        tx = packet["signed"]["tx_hash"]
        verified = native("verify", pin, waypoint, tx, args[0])
        verify_final(packet["bundle"], verified)
        return verified
    if ROLE == "consumer" and op == "apply":
        bundle, tx = args
        req = evidence(bundle)
        receipt = native("offline", pin, waypoint, tx, req["id"])
        verify_final(bundle, receipt)
        terms = bundle["terms"]
        effect = consume(req["service"], terms["job"], terms["artifact"])
        # The application effect itself is this unique durable production row.
        new = persist(req["id"], dict(effect=effect, artifact=req["artifact"], tx=tx))
        return {"inserted": new, "result": effect}
    raise ValueError("role has no such capability")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("optimized interpreter is unsupported")
    os.umask(0o077)
    if not KEY.exists():
        keypair(KEY)
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    print(
        json.dumps(
            Ed25519PrivateKey.from_private_bytes(KEY.read_bytes())
            .public_key()
            .public_bytes_raw()
            .hex()
        ),
        flush=True,
    )
    for line in sys.stdin.buffer:
        try:
            if len(line) > 65536:
                raise ValueError("frame")
            reply = [True, process(*json.loads(line))]
        except Exception as exc:
            reply = [False, type(exc).__name__ + " " + str(exc)[:360]]
        print(json.dumps(reply), flush=True)
