"""Experimental ALink bilateral envelope verifier. Never signs or broadcasts."""

import json
import re
import hashlib
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PROFILE = "ALink/Industry/0.21.0"
WORDS = "pin package buyer seller parent job nonce".split()
NUMBERS = "chain generation stage lot a b expires".split()
SHAPE = set(WORDS + NUMBERS + ["profile", "price", "step", "prior"])
PREFIX = b"ALink/Industry/0.21.0\0"


def require(condition):
    if not condition:
        raise ValueError("refused")


def negotiate(versions):
    require(
        type(versions) == list
        and 0 < len(versions) <= 8
        and all(type(v) == str and len(v) <= 48 for v in versions)
    )
    require(PROFILE in versions)
    return PROFILE


def canonical(fields):
    return json.dumps(
        fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("ascii")


def validate(blob, scope, now, ceiling, consumed):
    """Return the agreed digest for comparison with a native reservation.

    scope is a trusted expectation. consumed is a durable set of nonces supplied
    by the wallet. The caller must atomically record its nonce before submission.
    """
    require(
        type(blob) == bytes
        and len(blob) <= 8192
        and blob.count(b"{") == 6
        and blob.count(b"[") == 1
    )
    rows = json.loads(blob)
    require(isinstance(rows, list) and len(rows) == 3 and canonical(rows) == blob)
    prior = "0" * 64
    first = 0
    for i, row in enumerate(rows):
        require(isinstance(row, dict) and set(row) == {"body", "signature"})
        body = row["body"]
        require(isinstance(body, dict) and set(body) == SHAPE)
        require(
            all(
                type(body[k]) == str and re.fullmatch("[0-9a-f]{64}", body[k])
                for k in WORDS
            )
        )
        require(
            all(
                type(body[k]) == int and 0 <= body[k] < 2**53
                for k in NUMBERS + ["step", "price"]
            )
        )
        require(
            {k: body[k] for k in WORDS + NUMBERS} == scope
            and body["profile"] == PROFILE
        )
        require(body["step"] == i and body["prior"] == prior and body["chain"] == 4)
        require(
            body["buyer"] != body["seller"]
            and body["generation"] in (1, 2)
            and body["lot"] < 6
        )
        require(
            1 <= body["stage"] <= 3
            and (body["stage"] == 1) == (body["parent"] == "0" * 64)
        )
        require(min(body["a"], body["b"]) >= 10 and body["a"] + body["b"] <= 92)
        require(0 < body["expires"] - now <= 300 and body["nonce"] not in consumed)
        price = body["price"]
        require(120000 <= price <= 450000)
        if i == 0:
            first = price
        elif i == 1:
            require(price <= min(ceiling, first))
            agreed = price
        else:
            require(price == agreed)
        signer = body["buyer" if i == 1 else "seller"]
        require(
            type(row["signature"]) == str
            and re.fullmatch("[0-9a-f]{128}", row["signature"])
        )
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(signer)).verify(
            bytes.fromhex(row["signature"]), PREFIX + canonical(body)
        )
        prior = hashlib.sha256(canonical(row)).hexdigest()
    return prior, agreed
