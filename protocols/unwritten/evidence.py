"""The Market resource is taken directly from the transaction's certified write set."""

from packets import *


def unpack(raw):
    data = memoryview(bytes.fromhex(raw))

    def take(n):
        nonlocal data
        require(len(data) >= n)
        a = data[:n]
        data = data[n:]
        return a

    def num(n=8):
        return int.from_bytes(take(n), "little")

    def seq(fn):
        n = num(1)
        require(n <= 32)
        return [fn() for _ in range(n)]

    def record(layout):
        r = {}
        for k in layout.split():
            name, _, ty = k.partition(":")
            if ty == "v":
                v = seq(lambda: take(32).hex())
            elif ty == "a":
                v = take(32).hex()
            elif ty == "b":
                n = num(1)
                require(n in (0, 32))
                v = take(n).hex()
            else:
                v = num(1 if ty == "f" else 8)
            r[name] = v
        return r

    m = record(
        "pin:b charter:b roles:v generation manager:a mode votes cash reserve revenue spent uncertain standby continuity_paid issued output loss damaged decision service:b"
    )
    m["stock"] = seq(lambda: record("owner:a remaining rate digital:f revision"))
    m["reviews"] = seq(num)
    m["jobs"] = seq(
        lambda: record(
            "client:a request:b pieces durations max_price expiry generation source unit price fee reviewer stage solution evidence:b opinion until challenger correction used:f payment costs"
        )
    )
    require(not data)
    return m


def invariant(m):
    js = m["jobs"]
    require(m["cash"] >= m["reserve"] or m["mode"] == 9)
    require(m["uncertain"] == 240000 * (m["damaged"] == 21) and m["damaged"] in (0, 21))
    require(
        m["issued"]
        == m["output"]
        + m["loss"]
        + m["damaged"]
        + sum(x["remaining"] for x in m["stock"])
        + sum(j["pieces"] * 21 for j in js if j["stage"] == 1)
    )
    require(m["output"] == m["loss"] * 20)
    require(m["generation"] in range(1, 5))
    require(
        m["manager"]
        in [m["roles"][i] for i in {1: [0], 2: [3, 4], 3: [5], 4: [6]}[m["generation"]]]
    )
    for j in js:
        require(j["payment"] == (j["max_price"] if j["stage"] < 7 else 0))
        require(
            j["costs"]
            == (j["unit"] * j["pieces"] + j["fee"] if 1 <= j["stage"] <= 6 else 0)
        )
        require(not j["used"] or j["stage"] in (6, 7))
    require(m["revenue"] == sum(j["price"] for j in js if j["stage"] == 7))
    if m["mode"] != 9:
        require(
            m["cash"]
            + m["uncertain"]
            + m["standby"]
            + m["spent"]
            + sum(j["costs"] for j in js)
            == 4000000 + m["revenue"]
        )


def proof(d, c, txid, path, live=False):
    require(
        len(txid) == 66
        and txid.startswith("0x")
        and bytes.fromhex(txid[2:]).hex() == txid[2:]
    )
    cmd = [
        Path(os.environ["BIN"]) / "agent-wallet",
        "lot-proof" if live else "lot-replay",
        d,
        c["pin"],
        c["waypoint"],
        txid,
        path,
    ]
    run = sp.run(cmd, capture_output=True, timeout=50)
    require(run.returncode == 0, run.stderr[-310:])
    v = json.loads(run.stdout)
    require(v["tx_hash"] == txid and v["native_pin"] == c["pin"])
    if "market" in v:
        require(v["module"].removeprefix("0x") == c["target"][2:])
        m = unpack(v.pop("market"))
        require(
            m["pin"] == c["pin"]
            and m["charter"] == c["charter"]
            and m["roles"] == [c["addresses"][r][2:] for r in ROLES]
        )
        invariant(m)
        v["state"] = m
    return v


def records(d):
    return sorted((p for p in (d / "archive").glob("*/t-*.json")), key=lambda p: p.name)


def replay(d, c, p):
    r = load(p)
    txid = r["hash"]
    v = proof(d, c, txid, p.parent / (txid + ".bcs"))
    for k, f in [
        ("sender", "payer"),
        ("hash", "tx_hash"),
        ("function", "function"),
        ("version", "version"),
        ("sequence", "sequence"),
        ("success", "success"),
        ("args", "args"),
        ("root", "ledger_root"),
    ]:
        require(r[k] == v[f], k)
    require(r["gas"] == v["gas"] and r["refund"] == v["storage_refund"])
    require(r["sender"] == c["addresses"][r["role"]][2:])
    return r, v


def remember(d, c, who, txid, ms, seat):
    box = d / "archive" / who
    path = box / (txid + ".bcs")
    t = time.monotonic()
    for i in range(20):
        try:
            v = proof(d, c, txid, path, not path.exists())
            break
        except (ValueError, sp.TimeoutExpired):
            if i == 19 or path.exists():
                raise
            time.sleep(0.35)
    role = next(k for k, a in c["addresses"].items() if a[2:] == v["payer"])
    r = dict(
        state=v.get("state"),
        role=role,
        hash=txid,
        version=v["version"],
        sender=v["payer"],
        function=v["function"],
        sequence=v["sequence"],
        success=v["success"],
        args=v["args"],
        root=v["ledger_root"],
        gas=v["gas"],
        refund=v["storage_refund"],
        ms=ms,
        proof_ms=round((time.monotonic() - t) * 1000),
        seat=seat,
        epoch=v["epoch"],
        saved=time.time_ns(),
    )
    save(box / f't-{r["version"]:012d}.json', r)
    return r
