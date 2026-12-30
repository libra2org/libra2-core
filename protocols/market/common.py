"""Shared public deployment metadata and offline proof reader. No signing."""

import hashlib, json, os, sys, subprocess as sp, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ROLES = "director alpha beta gamma mill fab forge entrant review watcher rescue relay successor steward council registrar north east south".split()
LANG = ["rust", "python", "typescript"]
RIGHT = "state rev payer seller lane kind price fee until length score decision".split()


def ops(n):
    if n in ROLES[1:4] + ["successor"]:
        return "order abstain exercise cancel consume replace".split()
    if n in ROLES[4:8]:
        return "book ready deliver".split()
    return (
        dict(
            publisher="form",
            director="lock_window advance",
            steward="lock_window advance",
            review="review",
            watcher="inspect",
            rescue="restore cancel settle",
            relay="settle",
            council="succeed restrict",
            registrar="admit",
        )
        .get(n, "")
        .split()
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


FIELDS = "tick period active frozen generation admitted suspended earned paid refunds fees bars pieces cash claim escrow bonds".split()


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
    s.update(
        stock=[num() for _ in range(num(1))],
        busy=[num() for _ in range(num(1))],
        items=[
            dict({k: num() for k in RIGHT}, terms=blob(), artifact=blob())
            for _ in range(num(1))
        ],
    )
    require(not b)
    return s


def proof(d, c, h, live=False):
    require(len(h) == 66 and h == "0x" + bytes.fromhex(h[2:]).hex())
    path = d / "proofs" / (h + ".bcs")
    p = sp.run(
        [
            Path(os.environ["BIN"]) / "agent-wallet",
            "market-proof" if live and not path.exists() else "market-replay",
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


def participants():
    return dict(
        python=[
            os.environ["LIBRA2_SIGNER_PY"],
            "-B",
            str(ROOT / "libra2-python-sdk/examples/agent_market.py"),
        ],
        typescript=[
            os.environ["NODE"],
            "--experimental-strip-types",
            str(ROOT / "libra2-ts-sdk/examples/agent-market.mts"),
        ],
        rust=[os.environ["V"] + "/participant18"],
    )
