"""Private native network adapter. Neither a gateway nor broadcaster holds a trade key."""

import http.client
import hashlib, urllib.request, urllib.error
from wire13 import *


def read(path="", seat=0, data=None):
    endpoint = "http://" + C["nodes"][seat] + "/v1" + path
    req = urllib.request.Request(
        endpoint, data=data, headers={"Content-Type": "application/x.libra2.signed_transaction+bcs"}
    )
    for delay in (0.1, 0.3, 0.6, 1, 0):
        try:
            with urllib.request.urlopen(req, timeout=25) as f:
                return json.load(f)
        except urllib.error.HTTPError:
            raise
        except (OSError, http.client.HTTPException):
            if data is not None or not delay:
                raise
            time.sleep(delay)


def now():
    return int(read()["ledger_timestamp"]) // 1000000


def book(owner, i=0):
    return read("/accounts/" + ADDR[owner] + "/resource/" + C["target"] + "::Book", i)["data"]


def order(owner, key, i=0):
    return next(x for x in book(owner, i)["orders"] if x["id"] == "0x" + key)


def native(op, *args, ok=True):
    seq = int(read("/accounts/" + ADDR[ME])["sequence_number"])
    exp = now() + 100
    result = sp.run(
        [os.environ["LIBRA2_SIGNER_PY"], "-B", HERE / "signer13.py"],
        input=encode([op, list(args), seq, exp]),
        capture_output=True,
        check=True,
        timeout=10,
    )
    packet = json.loads(result.stdout)
    save("pending/" + str(seq), [op, digest(packet)])
    info = direct("broadcast", "intent.broadcast", dict(packet=packet, seq=seq, op=op, exp=exp))
    require(info["success"] == int(ok), op + " " + info["status"])
    save("receipt/" + str(seq), info)
    return info


def broadcast(actor, p):
    raw = bytes.fromhex(p["packet"]["tx"])
    require(len(raw) < 4096 and raw[:32].hex() == ADDR[actor][2:])
    txid = (
        "0x"
        + hashlib.sha3_256(
            hashlib.sha3_256(b"LIBRA::Transaction").digest() + b"\x00" + raw
        ).hexdigest()
    )
    old = get("tx/" + txid)
    if old:
        return old
    start = time.monotonic()
    try:
        require(read("/transactions", data=raw)["hash"] == txid)
    except urllib.error.HTTPError:
        raise
    except (OSError, http.client.HTTPException):
        pass  # reconcile exact hash; never retry with a new sequence
    for _ in range(240):
        try:
            r = read("/transactions/by_hash/" + txid)
            if "success" in r:
                break
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
        time.sleep(0.1)
    else:
        raise TimeoutError(txid)
    if not r["success"]:
        require("exchange" in r["vm_status"], r["vm_status"])
    info = dict(
        role=actor,
        sender=ADDR[actor][2:],
        sequence=p["seq"],
        hash=txid,
        version=int(r["version"]),
        function=p["op"],
        args=p["packet"]["args"],
        gas=int(r["gas_used"]) * int(r["gas_unit_price"]),
        success=int(r["success"]),
        bytes=len(raw),
        ms=round((time.monotonic() - start) * 1000),
        expiration=p["exp"],
        status=r["vm_status"][:150],
    )
    print(r["version"], actor, p["op"], info["success"], flush=True)
    return save("tx/" + txid, info)


def provision():
    gov = [ADDR["g" + str(i)] for i in range(3)]
    control = "pilot" if ME == "trial" else ME
    native(
        "found",
        ADDR[control],
        gov,
        1500000,
        800000,
        2000000,
        650000,
        350000 if ME == "trial" else 1000000,
        1550000,
        150000,
    )


def affordability(owner, provider, skill):
    b = book(owner)
    live = [r for r in b["orders"] if int(r["stage"]) != 6]
    pending = [r for r in live if int(r["stage"]) != 4]
    held = sum(int(r["price"]) + int(r["fee"]) for r in pending)
    require(held == int(b["held"]))
    vendor = sum(int(r["payment"]) for r in live if int(r["seller"], 16) == int(ADDR[provider], 16))
    category = sum(int(r["payment"]) + int(r["fee"]) for r in live if int(r["capability"]) == skill)
    liquid = sum(int(b[k]["value"]) for k in ("principal", "income"))
    gas = int(read("/accounts/" + ADDR[owner] + "/balance/0x1::libra2_coin::Libra2Coin"))
    limits = [
        liquid - held - int(b["protected"]),
        int(b["pending"]) - held,
        int(b["ceiling"]) - int(b["spent"]) - held,
        int(b["capability_limit"]) - category,
    ]
    return dict(
        remaining=(
            max(0, min(limits)) if gas >= 20000000 and b["active"] and not b["stopped"] else 0
        ),
        vendor=int(b["vendor_limit"]) - vendor,
        review=int(b["verification"]) - sum(int(r["fee"]) for r in pending),
        reserve=int(b["protected"]),
        held=held,
        gas=gas,
        obligations=[r["id"] for r in pending],
    )
