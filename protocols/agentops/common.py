"""Shared public deployment metadata and offline proof reader. No signing."""

import hashlib, json, os, sys, subprocess as sp, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ROLES = "director alpha beta gamma mill fab forge sponsor west north key1 key2 key3 key4 key5 key6 key7 challenger rescue".split()
LANG = ["rust", "typescript", "python"]
API = dict(
    publisher=["form"],
    director=["restrict", "accept", "fund", "replace", "wind"],
    sponsor=["review"],
    west=["rotate"],
    north=["review"],
    challenger=["challenge"],
    rescue=["resolve", "settle", "expire"],
)


def ops(n):
    if n in API:
        return API[n]
    i = ROLES.index(n)
    return (
        ["order", "consume"] if i <= 3 else ["cut", "deliver"] if i <= 6 else ["review"]
    )


def cmds():
    return dict(
        python=[
            os.environ["LIBRA2_SIGNER_PY"],
            "-B",
            str(ROOT / "libra2-python-sdk/examples/agent_ops.py"),
        ],
        typescript=[
            os.environ["NODE"],
            "--experimental-strip-types",
            str(ROOT / "libra2-ts-sdk/examples/agent-ops.mts"),
        ],
        rust=[os.environ["V"] + "/fed/debug/agent-ops"],
    )


def load(p):
    return json.loads(p.read_bytes())


def save(p, v):
    p.write_text(json.dumps(v, separators=(",", ":")))


def digest(v):
    return hashlib.sha256(
        json.dumps(v, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def require(ok, msg="invalid evidence"):
    if not ok:
        raise ValueError(msg)


FIELDS = "tick cycle stage revision customer machine provider production fee expiry a b c result dissent cash frozen claim demand costs income expenditure services fuel issued used".split()


def unpack(raw):
    b = bytes.fromhex(raw)

    def take(n):
        nonlocal b
        require(len(b) >= n)
        a, b = b[:n], b[n:]
        return a

    def num(n=8):
        return int.from_bytes(take(n), "little")

    def blob():
        return take(num(1)).hex()

    s = dict(
        pin=blob(),
        charter=blob(),
        roles=["0x" + take(32).hex() for _ in range(num(1))],
        writer="0x" + take(32).hex(),
    )
    s.update({k: num() for k in FIELDS})
    s.update(stock=[num() for _ in range(num(1))], contract=blob(), receipt=blob())
    require(not b)
    return s


def proof(d, c, h, live=False):
    require(len(h) == 66 and h == "0x" + bytes.fromhex(h[2:]).hex())
    path = d / "proofs" / (h + ".bcs")
    p = sp.run(
        [
            Path(os.environ["BIN"]) / "agent-wallet",
            "ops-proof" if live and not path.exists() else "ops-replay",
            d,
            c["pin"],
            c["waypoint"],
            h,
            path,
        ],
        capture_output=True,
        timeout=45,
    )
    require(not p.returncode, p.stderr[-350:])
    v = json.loads(p.stdout)
    require(v["tx_hash"] == h and v["native_pin"] == c["pin"])
    if "market" in v:
        m = unpack(v.pop("market"))
        require(
            v["module"].removeprefix("0x") == c["target"][2:]
            and m["pin"] == c["pin"]
            and m["charter"] == c["charter"]
            and m["roles"] == [c["addresses"][n] for n in ROLES]
            and m["writer"][2:] == v["payer"]
        )
        v["state"] = m
    return v
