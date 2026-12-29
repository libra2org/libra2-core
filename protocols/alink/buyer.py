"""Python buyer for the single-host ALink conformance marketplace."""
from pathlib import Path
import sys
import time

from alink import wallet
from alink.codec import canonical, decode, digest
from alink.v2 import Client, http_send


def run(root, port):
    trust = decode((root / "trust.json").read_bytes())
    deployment = wallet.deployment(trust)
    key = root / "agents/buyer.key"
    client = Client("buyer", key, deployment, http_send(port))
    call = client.call
    hello = call("link.negotiate", {"versions": ["0.2.0"]})
    if hello["deployment"] != deployment or hello["version"] != "0.2.0":
        raise ValueError("unknown deployment")
    offers = call("service.discover", {"category": "layout"})["offers"]
    offer = next(o for o in offers if o["provider"] == "supplier" and o["price"] == 3)
    args = dict(offer_id=offer["offer_id"], request_id="python-cut", job={"widths": [4, 6, 3, 7]})
    qid = digest("ALink/quote/v2", [deployment, "buyer", args])
    q = call("service.quote", args)
    if q["quote_id"] != qid or q["price"] != 3:
        raise ValueError("unrecognized quote")
    selector = {"quote_id": qid}
    if not call("intent.simulate", selector)["affordable"]:
        raise ValueError("insufficient funds")
    call("service.accept", selector)
    for _ in range(100):
        orders = call("service.list")["orders"]
        row = next(o for o in orders if o["quote_id"] == qid)
        if row["status"] == "VERIFIED" and row["verifier"] == "auditor":
            if row["artifact"] != {"cuts": [[4, 6], [3, 7]]}:
                raise ValueError("bad cuts")
            break
        time.sleep(0.05)
    else:
        raise TimeoutError("service unavailable")
    draft = call("intent.prepare", selector)
    expected = wallet.intent_for(trust, dict(request_id=qid, recipient="supplier", amount=3,
                                             purpose="layout"), draft["intent"]["expires"])
    iid = digest("ALink/intent/v1", expected)
    if canonical(draft) != canonical(dict(intent_id=iid, intent=expected)):
        raise ValueError("unexpected terms")
    call("intent.authorize", wallet.prove(key, trust, "buyer", "intent.commit", {"intent_id": iid}))
    receipt = call("intent.commit", {"intent_id": iid})
    if receipt["statement"]["intent_id"] != iid or not wallet.verify_receipt(trust, receipt):
        raise ValueError("unverified lab effect")
    return {"client": "python", "status": receipt["status"], "verified": True, "native_finality": False}


if __name__ == "__main__":
    print(canonical(run(Path(sys.argv[1]), int(sys.argv[2]))).decode())
