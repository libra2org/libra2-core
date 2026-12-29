"""Generate fresh signed ALink interoperability vectors. No private keys exported."""
from pathlib import Path
from tempfile import TemporaryDirectory

from alink import lab, wallet
from alink.codec import canonical, decode
from alink.v2 import Client
from contract import CATALOG


def vectors(root):
    pin = lab.init(root)["deployment"]
    trust = decode((root / "trust.json").read_bytes())
    gateway = lab.gateway(root, clock=lambda: 250)
    samples = {}

    def call(actor, method, params=None):
        c = Client(actor, root/"agents"/(actor+".key"), pin, gateway.handle, clock=lambda: 250)
        req = c.request(method, params)
        result = gateway.handle(req)
        if "result" not in result:
            raise ValueError((method, result))
        # Keep the method and actor, alter the correlation ID and invalidate the signature.
        bad = dict(req, id=("0" if req["id"][0] != "0" else "1")+req["id"][1:])
        error = gateway.handle(bad)
        if error["error"]["code"] != -32001 or gateway.handle(req)["error"]["code"] != -32003:
            raise ValueError("expected proof and replay refusals")
        samples.setdefault(method, {"request":req,"response":result,"negative":bad,"error":error})
        return result["result"]

    def buyer(op, args=None):
        return call("buyer", op, args)

    for op in ("link.discover", "link.health", "link.capabilities", "agent.describe", "agent.authenticate",
               "agent.status", "agent.capabilities", "wallet.balance", "wallet.describe", "wallet.mandate",
               "wallet.exposure", "wallet.obligations", "consensus.status", "consensus.epoch",
               "consensus.committee", "consensus.finality"):
        buyer(op)
    buyer("link.negotiate", {"versions":["0.2.0"]})
    buyer("agent.resolve", {"alias":"supplier"})
    msg = buyer("message.send", dict(recipient="supplier",text="Layout?",request_id="hello-1"))
    call("supplier", "message.list")
    call("supplier", "message.subscribe", {"cursor":0})
    call("supplier", "message.ack", {"message_id":msg["message_id"]})
    offer = call("supplier", "service.publish", dict(category="layout",price=3,expires=350,request_id="lot"))
    buyer("service.discover", {"category":"layout"})
    for action in ("decline", "cancel", "commit"):
        quote = buyer("service.quote", dict(offer,request_id=action,job={"widths":[4,6]}))
        q = dict(quote_id=quote["quote_id"])
        if action == "decline":
            call("supplier", "service.decline", q)
            continue
        buyer("intent.simulate", q)
        buyer("service.accept", q)
        call("supplier", "service.deliver", dict(q,artifact={"cuts":[[4,6]]}))
        call("auditor", "service.verify", dict(q,valid=True))
        buyer("service.list")
        draft = buyer("intent.prepare", q)
        iid = dict(intent_id=draft["intent_id"])
        auth = wallet.prove(root/"agents/buyer.key", trust, "buyer", "intent."+action, iid, 250)
        if action == "cancel":
            buyer("intent.cancel", auth)
            continue
        buyer("intent.authorize", auth)
        buyer("intent.commit", iid)
        for op in ("intent.status", "intent.reconcile", "settlement.status", "receipt.get", "receipt.verify"):
            buyer(op, iid)
    buyer("receipt.subscribe", {"cursor":0})
    buyer("ledger.audit")
    if set(samples) != {k for k in CATALOG if not k.startswith("native.")}:
        raise ValueError("missing vectors")
    return {"clock":250,"trust":trust,"public":gateway.agents,"examples":samples}


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        print(canonical(vectors(Path(tmp))).decode())
