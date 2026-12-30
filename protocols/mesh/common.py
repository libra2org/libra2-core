"""Shared public deployment metadata and offline proof reader. No signing."""

import hashlib, json, os, sys, subprocess as sp, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ROLES = "director alpha beta gamma mill fab forge scheduler backup review peer watcher rescue assembler relay planner rival vault standby".split()
LANG = ["rust", "python", "typescript"]


def ops(n):
    rules = dict(
        publisher="form",
        director="back replace rotate attest wind",
        alpha="open consume cancel",
        beta="open join consume cancel",
        gamma="open consume cancel",
        mill="allocate cut",
        fab="allocate cut",
        forge="allocate cut",
        scheduler="book deliver",
        backup="book deliver",
        review="verify",
        peer="verify correct",
        watcher="inspect",
        rescue="standby resolve",
        vault="archive",
        relay="settle",
        assembler="settle",
    )
    return rules.get(n, "").split()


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


FIELDS = "tick cycle stage revision customer machine n full price premium expiry scheduler planner allocated booked cut delivered archived verified inspected contested ready authorized consumed paid good claim_value recovered check_gas rescue_gas bars pieces used slots income expenditure fuel cash claim demand costs".split()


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
        graph=blob(),
        material=blob(),
        schedule=blob(),
        receipt=blob(),
    )
    require(not b)
    return s


def proof(d, c, h, live=False):
    require(len(h) == 66 and h == "0x" + bytes.fromhex(h[2:]).hex())
    path = d / "proofs" / (h + ".bcs")
    p = sp.run(
        [
            Path(os.environ["BIN"]) / "agent-wallet",
            "mesh-proof" if live and not path.exists() else "mesh-replay",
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
