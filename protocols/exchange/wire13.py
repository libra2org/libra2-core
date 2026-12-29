"""ALink 0.5.0 bindings and local participant journal."""

import json, os, sys, time, subprocess as sp, sqlite3, secrets
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "libra2-python-sdk/examples"))
import agent_exchange as link
from agent_exchange import encode, digest, require, sign, verify

D = Path(".")
C, SK = link.config(D)
ME = C["actor"]
PORT = C["ports"]
ADDR = C["addresses"]
LANG = ["python", "rust", "typescript"]
db = sqlite3.connect("state.sqlite", isolation_level=None)
db.execute("pragma synchronous=FULL")
db.execute("create table if not exists facts (k text primary key,v blob)")


def get(k, default=None):
    row = db.execute("select v from facts where k=?", (k,)).fetchone()
    return json.loads(row[0]) if row else default


def save(k, v):
    db.execute("insert into facts values(?,?)", (k, encode(v)))
    return v


def facts(prefix):
    return [
        json.loads(x[0])
        for x in db.execute(
            "select v from facts where substr(k,1,?)=? order by rowid", (len(prefix), prefix)
        )
    ]


def client(lang, peer):
    return {
        "python": [
            sys.executable,
            "-B",
            str(ROOT / "libra2-python-sdk/examples/agent_exchange.py"),
        ],
        "rust": [os.environ["EXCHANGE_LINK"]],
        "typescript": [
            os.environ["NODE"],
            "--experimental-strip-types",
            str(ROOT / "libra2-ts-sdk/examples/agent-exchange.mts"),
        ],
    }[lang] + [".", str(PORT[peer])]


def seal(kind, data):
    return sign(
        SK, dict(actor=ME, domain=C["domain"], kind=kind, expires=int(time.time()) + 600, data=data)
    )


def open_fact(packet, kind, actor):
    b = verify(packet, C["peers"][actor]["key"])
    require(
        b["domain"] == C["domain"]
        and b["kind"] == kind
        and b["actor"] == actor
        and time.time() < b["expires"] <= time.time() + 600
    )
    return b["data"]


def direct(peer, method, params):
    q, r = link.transmit(D, PORT[peer], peer, method, params)
    val = link.accept(C, peer, q, r)
    require("error" not in val, str(val)[:160])
    return val


def record(req, run):
    b = req["body"]
    key = "id/" + b["actor"] + "/" + b["id"]
    old = get(key)
    if old:
        require(old == digest(req), "id collision")
        return get("reply/" + key, {"error": "unknown"})
    save(key, digest(req))
    return save("reply/" + key, run())
