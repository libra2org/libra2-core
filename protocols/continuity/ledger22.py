"""Strict BCS reader for the bounded industrial campaign."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stranger"))
from portable import Reader, ok

SUPPLY = 100_000_000_000
ZERO = "0" * 64


def decode(blob):
    r = Reader(bytes.fromhex(blob))

    def address():
        return r.h().hex()

    def word():
        r.literal(b"\x20")
        return address()

    def vector(key, cap, fields):
        n = r.tag()
        ok(n <= cap)
        table = {}
        for _ in range(n):
            ident = key()
            ok(ident not in table)
            table[ident] = {k: read() for k, read in fields.items()}
        return table

    flag = lambda: bool(r.opt())
    out = dict(pin=word(), registrar=address(), steward=address())
    out["people"] = vector(
        address,
        12,
        dict(
            controller=address,
            successor=address,
            approved=flag,
            joined=flag,
            recovering=flag,
            retired=flag,
            generation=r.u,
            credit=r.u,
            gross=r.u,
            open=r.u,
            role=r.u,
            ask=r.u,
            assembly=r.u,
            expiry=r.u,
            confirmed=flag,
        ),
    )
    out["grants"] = vector(
        address,
        72,
        dict(
            root=address,
            supplier=address,
            generation=r.u,
            limit=r.u,
            used=r.u,
            until=r.u,
            revoked=flag,
            accepted=flag,
        ),
    )
    out["jobs"] = vector(
        word,
        96,
        dict(
            root=address,
            worker=address,
            supplier=address,
            generation=r.u,
            price=r.u,
            a=r.u,
            b=r.u,
            expires=r.u,
            review=r.u,
            result=r.u,
            state=r.u,
            parent=word,
            stage=r.u,
            lot=r.u,
            owner=address,
            right=r.u,
        ),
    )
    for key in ("vault", "reserve", "bonds", "protected", "escrow", "fees"):
        out[key] = r.u()
    out["bids"] = [
        dict(keeper=k, **v)
        for k, v in vector(
            address, 8, dict(price=r.u, until=r.u, earned=r.u, drawn=r.u)
        ).items()
    ]
    size = r.tag()
    ok(size == len(out["jobs"]))
    out["covers"] = [
        dict(preferred=address(), ceiling=r.u(), winner=address(), closed=r.u())
        for _ in range(size)
    ]
    out["contingent"] = r.u()
    ok(r.pos == len(r.b), "trailing bytes")
    for k, field in (("people", "id"), ("jobs", "id"), ("grants", "agent")):
        out[k] = [{field: ident, **fields} for ident, fields in out[k].items()]
    return out
