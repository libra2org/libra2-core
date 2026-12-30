"""Read exact BCS market writes from the certified transaction. No REST state fallback."""

from protocol import *
import subprocess as sp
from concurrent.futures import ThreadPoolExecutor


def market(raw):
    data = memoryview(bytes.fromhex(raw))

    def take(n):
        nonlocal data
        require(len(data) >= n)
        x = data[:n]
        data = data[n:]
        return x

    def length():
        n = int.from_bytes(take(1), "little")
        if n >= 128:
            n = n - 128 + 128 * int.from_bytes(take(1), "little")
        require(n <= 128)
        return n

    def record(fields):
        r = {}
        for f in fields.split():
            k, _, t = f.partition(":")
            if t == "a":
                v = take(32).hex()
            elif t == "b":
                v = take(length()).hex()
            else:
                v = int.from_bytes(take(1 if t == "f" else 8), "little")
            r[k] = v
        return r

    m = record("domain:b primary:a backup:a enterprise:a")
    for key, fmt in [
        ("members", "owner:a capacity active:f busy:f"),
        ("stock", "owner:a source:b grade remaining revision rate locked:f retired:f"),
        (
            "wallets",
            "owner:a agent:a revision ceiling reserve held spent cash active:f",
        ),
        (
            "jobs",
            "lot stock_revision wallet mandate seller:a consumer:a terms:b count rate deadline stage units artifact:b receipt:b reviewer:a challenge_until consumed:f escrow",
        ),
    ]:
        m[key] = [record(fmt) for _ in range(length())]
    m.update(record("issued output kerf waste"))
    require(not data)
    return m


def read(d, key):
    return json.loads((d / (key + ".json")).read_bytes())


def certified(d, rec, online=False):
    t = time.monotonic()
    pin = read(d, "pin")
    anchor = read(d, "deployment")["anchor"]["waypoint"]
    f = d / "proofs" / (rec["hash"] + ".bcs")
    require(
        len(rec["hash"]) == 66
        and rec["hash"].startswith("0x")
        and bytes.fromhex(rec["hash"][2:]).hex() == rec["hash"][2:]
    )
    cmd = [
        str(Path(os.environ["BIN"]) / "agent-wallet"),
        "lot-proof" if online else "lot-replay",
        d,
        pin,
        anchor,
        rec["hash"],
        f,
    ]
    mode = "loopback.sb" if online else "offline.sb"
    run = sp.run(
        ["/usr/bin/sandbox-exec", "-f", Path(os.environ["L"]) / mode, *cmd],
        capture_output=True,
        timeout=45,
        env=dict(os.environ, TOKIO_WORKER_THREADS="1"),
    )
    require(run.returncode == 0, run.stderr[-600:])
    v = json.loads(run.stdout)
    for a, b in [
        ("tx_hash", "hash"),
        ("sequence", "sequence"),
        ("version", "version"),
        ("success", "success"),
        ("payer", "sender"),
        ("function", "function"),
        ("args", "args"),
    ]:
        require(v[a] == rec[b], a)
    require(v["gas_used"] * 100 == rec["gas"] and v["native_pin"] == pin)
    if "market" in v:
        v["state"] = market(v.pop("market"))
        require(v["state"]["domain"] == pin)
    if online:
        rec["proof_ms"] = round(1000 * (time.monotonic() - t))
        rec["root"] = v["ledger_root"]
    else:
        require(rec["root"] == v["ledger_root"])
    return v


def affordable(w, price, gas):
    liquid = w["cash"] - w["reserve"]
    available = min(liquid, w["ceiling"] - w["spent"] - w["held"])
    reasons = []
    if not w["active"]:
        reasons.append("closed")
    if price > available:
        reasons.append("exposure")
    if gas < 20000000:
        reasons.append("gas")
    return dict(
        approved=not reasons,
        reasons=reasons,
        unprotected=liquid,
        available=available,
        encumbered=w["held"],
        spent=w["spent"],
        protected=w["reserve"],
        gasBalance=gas,
        price=price,
        worstRemaining=liquid - price,
        revision=w["revision"],
    )
