"""ALink 0.6 service surface on the existing mutually authenticated transport."""

import hashlib
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parents[2] / "libra2-python-sdk/examples"))
from agent_exchange import digest, encode, require, verify

VERSION = "0.6.0"
LANG = ["python", "rust", "typescript"]
METHODS = {
    "link.negotiate": ("version", "version"),
    "inventory.discover": ("grade", "rows"),
    "quote.request": (
        "lot revision pieces bid",
        "lot revision pieces rate seller fee admin",
    ),
    "verify.request": (
        "agreement delivery",
        "method revision result artifact evidence terms",
    ),
    "agreement.recover": ("terms", "terms version stage"),
    "capability.describe": ("version", "version role limits"),
}
ABI = dict(
    init="baaa",
    admit="au",
    leave="",
    open="auuu",
    rotate="uua",
    close="u",
    register="buuu",
    split="uuub",
    transfer="uua",
    combine="uuuu",
    retire="uu",
    reserve="uuuuauuu ab".replace(" ", ""),
    begin="ubu",
    deliver="ubb",
    review="ubbu",
    challenge="ub",
    resolve="u",
    expire="u",
    settle="ub",
    consume="ub",
)


def schema(method, data, output=False):
    require(method in METHODS)
    require(
        type(data) is dict
        and sorted(data) == sorted(METHODS[method][int(output)].split())
    )
    for k, v in data.items():
        if k in (
            "lot",
            "revision",
            "pieces",
            "rate",
            "grade",
            "bid",
            "fee",
            "admin",
            "result",
            "stage",
        ) or (k == "version" and method == "agreement.recover"):
            require(type(v) is int and 0 <= v < 2**53)
        elif k in ("delivery", "agreement"):
            require(type(v) is dict)
        elif k == "rows":
            require(type(v) is list and len(v) <= 64)
        elif k == "version":
            require(v == VERSION)
        else:
            require(type(v) is str and 0 < len(v) <= 256)
    return data


def mcp(method, data):
    """MCP returns proposals only. It cannot submit, sign or reveal keys."""
    schema(method, data)
    return {"kind": "proposal", "version": VERSION, "method": method, "params": data}


def artifact(terms, units):
    return hashlib.sha3_256(
        bytes.fromhex(terms)
        + units.to_bytes(8, "little")
        + (20 * units).to_bytes(8, "little")
    ).hexdigest()


def service(c, method, p):
    schema(method, p)
    role = c["actor"]
    if method == "link.negotiate":
        return {"version": VERSION}
    if method == "capability.describe":
        return dict(
            version=VERSION,
            role=role,
            limits="cut-v1 20+1, ten pieces, signed software inspection, fee 60000",
        )
    if method == "inventory.discover":
        return dict(
            rows=[
                x
                for x in c["stock"]
                if x["grade"] == p["grade"] and not x["locked"] and not x["retired"]
            ]
        )
    if method == "quote.request":
        s = c["stock"][p["lot"]]
        require(
            role == s["seller"]
            and s["revision"] == p["revision"]
            and not s["locked"]
            and not s["retired"]
        )
        require(0 < p["pieces"] <= 10 and 21 * p["pieces"] <= s["remaining"])
        floor = s["rate"]
        require(not p["bid"] or p["bid"] >= floor)
        return dict(
            lot=p["lot"],
            revision=p["revision"],
            pieces=p["pieces"],
            seller=role,
            rate=floor + 5000 if not p["bid"] else p["bid"],
            fee=60000,
            admin=20000,
        )
    if method == "agreement.recover":
        j = c["claims"][p["terms"]]
        return dict(terms=p["terms"], version=j["version"], stage=j["stage"])
    require(role in ("primary", "backup"))
    a, d = p["agreement"], p["delivery"]
    require(
        set(a)
        == set(
            "lot revision pieces rate seller fee admin pin wallet mandate source length deadline method consumer profile primary backup enterprise".split()
        )
    )
    require(set(d) == set("units parts loss artifact".split()))
    require(
        a["profile"] == VERSION
        and a["primary"] != a["backup"]
        and a["fee"] == 60000
        and a["admin"] == 20000
    )
    require(
        all(
            type(v) is int and 0 < v < 2**53
            for v in [a["rate"], a["length"], d["units"], d["loss"]]
        )
    )
    require(1 <= a["pieces"] <= 10 and len(a["source"]) == 64)
    require(
        a["pin"] == c["domain"]
        and a["seller"] != role
        and 0 < d["units"] <= a["pieces"]
    )
    require(a["length"] >= 21 * a["pieces"] and a["method"] == "cut-v1")
    ok = (
        d["artifact"] == artifact(digest(a), d["units"])
        and d["parts"] == [20] * d["units"]
        and d["loss"] == d["units"]
    )
    return dict(
        method=a["method"],
        revision=1,
        result=d["units"] * a["rate"] if ok else 0,
        artifact=d["artifact"],
        evidence=digest(p),
        terms=digest(a),
    )


def command(language, folder, port):
    root = BASE.parents[2]
    argv = {
        "rust": [os.environ["EXCHANGE_LINK"]],
        "python": [
            sys.executable,
            "-B",
            str(root / "libra2-python-sdk/examples/agent_exchange.py"),
        ],
        "typescript": [
            os.environ["NODE"],
            "--experimental-strip-types",
            str(root / "libra2-ts-sdk/examples/agent-exchange.mts"),
        ],
    }
    return argv[language] + [str(folder), str(port)]


def serve():
    import subprocess as sp

    c = json.loads(Path("config.json").read_bytes())
    db = sqlite3.connect("journal.sqlite")
    db.execute(
        "create table if not exists replies(k text primary key, request text, result blob)"
    )
    child = sp.Popen(
        command(c["language"], ".", c["port"]), stdin=sp.PIPE, stdout=sp.PIPE
    )
    require(child.stdout.readline() == b"READY\n")
    print("READY", flush=True)
    for line in child.stdout:
        msg = json.loads(line)
        try:
            b = verify(msg, c["peers"][msg["body"]["actor"]]["key"])
            require(
                b["domain"] == c["domain"]
                and b["to"] == c["actor"]
                and b["version"] == VERSION
                and b["expires"] > time.time()
            )
            if b["method"] == "verify.request":
                require(b["params"]["agreement"]["seller"] == b["actor"])
            key = b["actor"] + "/" + b["id"]
            row = db.execute(
                "select request,result from replies where k=?", (key,)
            ).fetchone()
            if row:
                require(row[0] == digest(msg))
                value = json.loads(row[1])
            else:
                view = json.loads(Path("view.json").read_bytes())
                value = service(dict(c, **view), b["method"], b["params"])
                schema(b["method"], value, True)
                with db:
                    db.execute(
                        "insert into replies values(?,?,?)",
                        (key, digest(msg), encode(value)),
                    )
        except Exception:
            value = {"error": "invalid"}
        child.stdin.write(encode(value) + b"\n")
        child.stdin.flush()


def contract():
    return dict(
        version=VERSION,
        wire="TLS1.3 pinned mutual certificates. Signed sorted compact ASCII JSON, LF, 65536 bytes, u53, depth 32, no floats or null.",
        policy="Explicit local profile. No downgrade. Signed 120s actor/domain/recipient nonce. Identical live retries return the prior result. Conflict or invalid input returns error=invalid. Timeout means unknown.",
        methods={
            m: dict(request=a.split(), reply=b.split()) for m, (a, b) in METHODS.items()
        },
        native={k: list(v) for k, v in ABI.items()},
        types=dict(a="address32", u="u64le", b="BCS bytes"),
        transport="Authenticated AgentLink calls plus signed AssetLink Move entry functions on the pinned immutable lot module. Native state and proof retrieval by version via agent-wallet lot-proof.",
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(json.dumps(contract(), indent=2))
    else:
        serve()
