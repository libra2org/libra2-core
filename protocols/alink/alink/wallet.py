"""AgentWallet. A machine credential approves a typed mandate, never arbitrary bytes."""
import os
import re
import time
from pathlib import Path
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from . import abft
from .codec import canonical, digest

ID = re.compile(r"[a-zA-Z0-9._-]{1,96}")
HEX = re.compile("[0-9a-f]{64}")
INITIAL = {"buyer": 110, "buyer2": 110, "supplier": 30, "partner": 20,
           "verifier": 10, "member1": 10, "member2": 10}
POLICY = {"from": "buyer", "to": "supplier", "purpose": "layout",
          "asset": "LAB", "max_each": 12, "max_total": 24, "min_reserve": 4}
SCOPE = "local-lab-only"


def keypair(path):
    sk = Ed25519PrivateKey.generate()
    fd = os.open(path, os.O_EXCL | os.O_CREAT | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(sk.private_bytes_raw())
        f.flush()
        os.fsync(f.fileno())
    return sk.public_key().public_bytes_raw().hex()


def _sign(path, public, body):
    path = Path(path)
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise ValueError("private key access")
    sk = Ed25519PrivateKey.from_private_bytes(path.read_bytes())
    if sk.public_key().public_bytes_raw().hex() != public:
        raise ValueError("credential mismatch")
    return sk.sign(canonical(body)).hex()


def _check(pub, body, sig):
    if type(sig) is not str or not re.fullmatch("[0-9a-f]{128}", sig):
        raise ValueError("signature encoding")
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(pub)).verify(
            bytes.fromhex(sig), canonical(body))
    except InvalidSignature:
        raise ValueError("invalid signature") from None


def deployment(trust):
    return digest("ALink/deployment/v1", trust)


def prove(key, trust, actor, method, params, now=None):
    """Agent-side SDK helper. The signing key stays in the agent process."""
    until = (int(time.time()) if now is None else now) + 60
    if method not in ("message.send", "message.list", "intent.commit", "intent.cancel", "native.relay"):
        raise ValueError("unsupported agent operation")
    body = ["ALink/proof/v1", deployment(trust), actor, method, params, until]
    return {**params, "proof": {"actor": actor, "expires": until,
            "signature": _sign(key, trust["agents"][actor], body)}}


def authenticate(trust, actor, method, params, proof, now):
    if (type(proof) is not dict or set(proof) != {"actor", "expires", "signature"}
            or proof["actor"] != actor or actor not in trust["agents"]
            or type(proof["expires"]) is not int or not now < proof["expires"] <= now + 90):
        raise ValueError("invalid proof or time")
    _check(trust["agents"][actor], ["ALink/proof/v1", deployment(trust), actor,
                                   method, params, proof["expires"]], proof["signature"])


def intent_for(trust, args, expiry):
    if (type(args) is not dict or set(args) != {"recipient", "amount", "purpose", "request_id"}
            or type(args["request_id"]) is not str or not ID.fullmatch(args["request_id"])
            or type(expiry) is not int or type(args["amount"]) is not int
            or not 1 <= args["amount"] <= POLICY["max_each"]
            or args["recipient"] != POLICY["to"] or args["purpose"] != POLICY["purpose"]
            or trust["policy"] != POLICY):
        raise ValueError("outside mandate")
    return {**args, "sender": POLICY["from"], "asset": POLICY["asset"], "expires": expiry,
            "deployment": deployment(trust), "policy": digest("ALink/policy/v1", POLICY)}


def _balances(before, n):
    if (type(before) is not dict or set(before) != set(INITIAL)
            or any(type(x) is not int or x < 0 for x in before.values())
            or sum(before.values()) != 300):
        raise ValueError("unbalanced state")
    spent = INITIAL["buyer"] - before["buyer"]
    if (spent < 0 or spent + n > POLICY["max_total"] or before["buyer"] - n < POLICY["min_reserve"]
            or before != dict(INITIAL, buyer=110-spent, supplier=30+spent)):
        raise ValueError("budget exhausted")
    return dict(before, buyer=before["buyer"] - n, supplier=before["supplier"] + n)


def check_step(trust, step):
    """Recompute the only admissible asset operation under this profile."""
    if set(step) != {"deployment", "height", "parent", "intent_id", "intent", "proof",
                    "at", "before", "after"}:
        raise ValueError("statement fields")
    intent = step["intent"]
    terms = {k: intent[k] for k in ("recipient", "amount", "purpose", "request_id")}
    if (canonical(intent_for(trust, terms, intent["expires"])) != canonical(intent)
            or type(step["height"]) is not int or not 1 <= step["height"] <= 24
            or not HEX.fullmatch(step["parent"]) or step["deployment"] != deployment(trust)
            or step["intent_id"] != digest("ALink/intent/v1", intent)
            or type(step["at"]) is not int or not step["at"] < intent["expires"] <= step["at"]+300):
        raise ValueError("invalid intent")
    authenticate(trust, "buyer", "intent.commit", {"intent_id": step["intent_id"]},
                 step["proof"], step["at"])
    if canonical(step["after"]) != canonical(_balances(step["before"], intent["amount"])):
        raise ValueError("incorrect effect")


def authorize(root, trust, intent, proof, before, height, parent, now):
    """Only a fully checked statement reaches the lab economic signer."""
    statement = dict(deployment=deployment(trust), height=height, parent=parent,
                     intent_id=digest("ALink/intent/v1", intent), intent=intent, proof=proof,
                     at=now, before=before, after=_balances(before, intent["amount"]))
    check_step(trust, statement)
    return dict(statement, wallet_signature=_sign(Path(root)/"wallet.key", trust["wallet"],
                                                ["ALink/wallet/v1", statement]))


def check_authorization(trust, statement):
    unsigned = dict(statement)
    sig = unsigned.pop("wallet_signature")
    check_step(trust, unsigned)
    _check(trust["wallet"], ["ALink/wallet/v1", unsigned], sig)


def verify_receipt(trust, receipt):
    """Verify one lab receipt under a supplied pin. Use audit() for ancestry."""
    try:
        if (type(receipt) is not dict or set(receipt) != {"status", "statement", "certificate"}
                or receipt["status"] != "LAB_COMMITTED" or trust["scope"] != SCOPE
                or trust["opening"] != INITIAL):
            return False
        check_authorization(trust, receipt["statement"])
        return abft.verify(trust["committee"], receipt["statement"], receipt["certificate"])
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
        return False


def audit(trust, receipts):
    parent = deployment(trust)
    balances = INITIAL.copy()
    seen = set()
    for height, r in enumerate(receipts, 1):
        if not verify_receipt(trust, r):
            raise ValueError("invalid receipt")
        s = r["statement"]
        rid = s["intent"]["request_id"]
        if (s["parent"] != parent or s["height"] != height or s["before"] != balances
                or rid in seen):
            raise ValueError("invalid receipt chain")
        seen.add(rid)
        balances = s["after"]
        parent = r["certificate"]["statement_id"]
    return {"balances": balances, "height": len(seen), "head": parent}
