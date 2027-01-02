"""Standalone chain-4 EntryFunction proof checker. No Libra2 code or network.
Uses the cryptography library for Ed25519 and blst for BLS committee signatures.
The default requires success. Only explicit lot abort checks admit a failed outcome.
"""

import ctypes
import hashlib
import json
import os
import sys
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def ok(test, msg="invalid proof"):
    if not test:
        raise ValueError(msg)


def sha(x):
    return hashlib.sha3_256(x).digest()


def prefix(s):
    return sha(b"LIBRA::" + s.encode())


def hashed(s, x):
    return sha(prefix(s) + x)


def le(n):
    return n.to_bytes(8, "little")


class Reader:
    def __init__(self, b):
        ok(0 < len(b) <= 4194304)
        self.b = b
        self.pos = 0

    def take(self, n):
        self.pos += n
        ok(0 <= n and self.pos <= len(self.b), "truncated")
        return self.b[self.pos - n : self.pos]

    def u(self):
        return int.from_bytes(self.take(8), "little")

    def tag(self):
        x = 0
        for i in range(5):
            b = self.take(1)[0]
            x |= (b & 127) << (7 * i)
            if b < 128:
                ok((not i or b) and x < 1 << 32, "noncanonical length")
                return x
        raise ValueError("length")

    def vec(self):
        return self.take(self.tag())

    def literal(self, x):
        ok(self.take(len(x)) == x, "unexpected type at " + str(self.pos - len(x)))

    def h(self):
        return self.take(32)

    def block(self, start):
        return self.b[start : self.pos]

    def opt(self):
        v = self.tag()
        ok(v in (0, 1))
        return v


def cert(r):
    r.literal(b"\0")
    begin = r.pos
    epoch = r.u()
    r.u()
    r.h()
    root = r.h()
    v, t = r.u(), r.u()
    state = r.pos
    roster = []
    if r.opt():
        ok(r.u() == epoch + 1 and r.tag() == 7, "roster")
        for _ in range(7):
            addr, key, power = r.take(32), r.vec(), r.u()
            ok(len(key) == 48 and power == 10)
            roster.append((addr, key))
        ok(len(set(a for a, _ in roster)) == len(set(k for _, k in roster)) == 7)
    waypoint = hashed(
        "Ledger2WaypointConverter", le(epoch) + root + le(v) + le(t) + r.block(state)
    )
    r.h()
    signed = prefix("LedgerInfo") + r.block(begin)
    bits = r.vec()
    signature = r.vec() if r.opt() else None
    return epoch, root, v, roster, waypoint, bits, signature, signed


def quorum(chain, head, anchor, lib):
    trusted = []
    last = -1
    for n, (e, root, v, committee, wp, mask, sig, message) in enumerate(chain + [head]):
        ok(n == e and v > last, "epoch order")
        last = v
        if n == 0:
            ok(v == 0 and anchor == "0:" + wp.hex() and committee, "checkpoint")
            trusted = committee
            continue
        ok(
            committee == trusted or (not committee and n == len(chain)),
            "unexpected committee",
        )
        ok(len(mask) == 1 and not mask[0] & 1 and sig and len(sig) == 96, "bitmap")
        keys = [key for i, (_, key) in enumerate(trusted) if mask[0] & (128 >> i)]
        ok(len(keys) >= 5, "weight")
        ok(
            lib(b"".join(keys), len(keys), sig, message, len(message)) == 1,
            "certificate",
        )


def type_tag(r, depth=0):
    ok(depth < 12)
    tag = r.tag()
    if tag == 6:
        type_tag(r, depth + 1)
    elif tag == 7:
        r.take(32)
        r.vec()
        r.vec()
        for _ in range(r.tag()):
            type_tag(r, depth + 1)
    else:
        ok(tag <= 10)


def changes(r, pub, *, aborted=False):
    start = r.pos
    r.literal(b"\0")
    market = None
    for _ in range(r.tag()):
        variant = r.tag()
        ok(variant in (0, 1))
        addr, path = r.take(32), r.vec()
        op = r.tag()
        ok(op <= 5)
        data = None if op in (2, 5) else r.vec()
        if op >= 3:
            r.take(24 if r.opt() else 16)
        if (
            variant == 0
            and addr == pub
            and path == b"\x01" + pub + b"\x03lot\x06Market\0"
        ):
            ok(not aborted and market is None and data)
            market = data
    return hashed("WriteSet", r.block(start)), market


def verify(raw, anchor, txid, pin, publisher, library, *, abort_code=None):
    r = Reader(raw)
    version = r.u()
    transaction = r.pos
    r.literal(b"\0")
    start = r.pos
    sender, seq = r.take(32), r.u()
    r.literal(b"\x02")
    module, name, method = r.take(32), r.vec(), r.vec()
    ok(name == b"lot" and module.hex() == publisher, "module")
    r.literal(b"\0")
    args = [r.vec() for _ in range(r.tag())]
    ok(args and args[0] == b"\x20" + bytes.fromhex(pin), "pin")
    units, price, expiry = r.u(), r.u(), r.u()
    ok(units in (10000, 20000) and price == 100)
    r.literal(b"\x04")
    msg = prefix("RawTransaction") + r.block(start)
    r.literal(b"\0")
    pk, sig = r.vec(), r.vec()
    ok(sha(pk + b"\0") == sender)
    Ed25519PublicKey.from_public_bytes(pk).verify(sig, msg)
    h = hashed("Transaction", r.block(transaction))
    ok(h.hex() == txid, "transaction")
    begin = r.pos
    r.literal(b"\0")
    gas = r.u()
    if abort_code is None:
        r.literal(b"\0")
    else:
        # ExecutionStatus::MoveAbort, Module, exact publisher::lot, no optional metadata.
        ok(type(abort_code) is int and 1 <= abort_code <= 7)
        r.literal(b"\x02\x00" + module + b"\x03lot" + le(abort_code) + b"\0")
    ok(gas <= units and r.h() == h)
    events_root, writes = r.h(), r.h()
    for _ in range(2):
        if r.opt():
            r.h()
    info = r.block(begin)
    hashes = []
    fees = []
    for _ in range(r.tag()):
        start = r.pos
        if r.opt() == 0:
            r.take(48)
        t = r.pos
        type_tag(r)
        kind = r.block(t)
        data = r.vec()
        if kind == b"\x07" + bytes(31) + b"\x01\x0ftransaction_fee\x0cFeeStatement\x00":
            ok(
                len(data) == 40 and int.from_bytes(data[:8], "little") == gas,
                "fee units",
            )
            fees.append(gas * price - int.from_bytes(data[-8:], "little"))
        hashes.append(hashed("ContractEvent", r.block(start)))
    ok(hashes and len(fees) == 1 and fees[0] >= 0, "fee statement")
    while len(hashes) > 1:
        if len(hashes) % 2:
            hashes.append(b"ACCUMULATOR_PLACEHOLDER_HASH".ljust(32, b"\0"))
        hashes = [
            hashed("EventAccumulator", x + y) for x, y in zip(hashes[::2], hashes[1::2])
        ]
    ok(hashes[0] == events_root, "event accumulator")
    r.h()  # REST's claimed root is not a trust anchor.
    computed, market = changes(r, module, aborted=abort_code is not None)
    ok(computed == writes, "write set")
    ok(bool(market) == (abort_code is None), "market presence")
    root = hashed("TransactionInfo", info)
    count = r.tag()
    ok(count <= 63 and version < 1 << count)
    for i in range(count):
        sib = r.h()
        root = hashed(
            "TransactionAccumulator", sib + root if (version >> i) & 1 else root + sib
        )
    r.literal(info)
    head = cert(r)
    ok(
        version <= head[2] and head[1] == root and count == head[2].bit_length(),
        "inclusion",
    )
    n = r.tag()
    ok(1 <= n <= 512)
    chain = [cert(r) for _ in range(n)]
    ok(r.pos == len(raw))
    check = ctypes.CDLL(str(library)).check_committee
    check.argtypes = [
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_size_t,
    ]
    check.restype = ctypes.c_int
    quorum(chain, head, anchor, check)
    return dict(
        hash=h.hex(),
        epoch=head[0],
        version=version,
        sender=sender.hex(),
        sequence=seq,
        method=method.decode("ascii"),
        args=[x.hex() for x in args],
        gasUnits=gas,
        unitPrice=price,
        netFee=fees[0],
        market=market.hex() if market is not None else None,
        **({"abortCode": abort_code} if abort_code is not None else {}),
    )


if __name__ == "__main__":
    path, anchor, txid, pin, pub, library = sys.argv[1:]
    print(json.dumps(verify(Path(path).read_bytes(), anchor, txid, pin, pub, library)))
