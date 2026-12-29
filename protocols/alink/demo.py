"""Headless agents exchange a service request, sign a purchase and replay one receipt."""
from pathlib import Path
from tempfile import TemporaryDirectory

from alink.codec import canonical, decode
from alink.wallet import prove, verify_receipt, deployment
from alink.service import initialize
from client import Client, ResponseError


def run(root):
    initialize(root)
    trust = decode((root/"trust.json").read_bytes())
    with Client(root) as link:
        assert link.call("link.discover")["deployment"] == deployment(trust)

        def act(who, method, **args):
            return link.call(method, prove(root/"agents"/(who+".key"), trust, who, method, args))

        act("buyer", "message.send", recipient="supplier", request_id="req-1",
            text="Quote for the layout service?")
        msg = act("supplier", "message.list")["messages"][0]
        assert msg["body"]["request_id"] == "req-1"
        act("supplier", "message.send", recipient="buyer", request_id="quote-1",
            text="5 LAB per layout")
        assert act("buyer", "message.list")["messages"][0]["proof"]["actor"] == "supplier"
        # An independently programmed mandate decides. Never execute message text.
        mandate = dict(recipient="supplier", purpose="layout", amount=5, request_id="layout-1")
        preview = link.call("intent.prepare", mandate)
        args = {"intent_id": preview["intent_id"]}
        try:
            link.call("intent.commit", args)
        except ResponseError as e:
            assert e.code == -32001
        else:
            raise RuntimeError("app acquired spending power")
        from alink.codec import digest
        from alink.wallet import intent_for
        expected = intent_for(trust, mandate, preview["intent"]["expires"])
        if preview["intent"] != expected or digest("ALink/intent/v1", expected) != args["intent_id"]:
            raise RuntimeError("untrusted preview")
        result = act("buyer", "intent.commit", **args)
        if not verify_receipt(trust, result) or act("buyer", "intent.commit", **args) != result:
            raise RuntimeError("bad lab receipt")
        summary = link.call("ledger.audit")
        print(canonical(dict(summary, payment=result["status"], replay="same receipt",
                             messages=2, unsigned_spend="rejected")).decode())


if __name__ == "__main__":
    with TemporaryDirectory() as d:
        run(Path(d))
