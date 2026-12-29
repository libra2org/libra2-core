"""Read-only ALink observations of a configured local Libra2 chain-4 REST node.

The service operator pins the loopback port at startup. No peer-supplied URLs,
redirects, proxy variables or write methods are supported. Only the public,
typed metadata below crosses into ALink. Never unlock funds using this API.
Chain ID 4 identifies the lab network class, not a specific genesis or a
trusted validator set. No transaction inclusion or execution proof is checked.

Wire format: libra2org/libra2-core 90001083e0, api/src/transactions.rs,
api/src/response.rs and api/types/src/{index,headers,transaction}.rs.
U64 values stay decimal strings to preserve precision for other runtimes.
"""

from http.client import HTTPConnection, HTTPException
import json
import re


_BASE = re.compile(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/v1")
_HASH = re.compile(r"0x[0-9a-f]{64}")
_LIMIT = 1 << 20


def _u64(value):
    if (not isinstance(value, str) or not re.fullmatch(r"0|[1-9][0-9]{0,19}", value)
            or int(value) >= 1 << 64):
        raise ValueError("invalid Libra2 U64")
    return value


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate field in node response")
    return obj


def _reject_constant(_):
    raise ValueError("invalid JSON number")


def _read(base, suffix):
    address = _BASE.fullmatch(base) if isinstance(base, str) else None
    if not address or int(address[1]) > 65535:
        raise ValueError("use a pinned http://127.0.0.1:PORT/v1 Libra2 lab endpoint")
    conn = HTTPConnection("127.0.0.1", int(address[1]), timeout=2)
    try:
        conn.request("GET", "/v1" + suffix, headers={"Accept": "application/json"})
        with conn.getresponse() as reply:
            if reply.status != 200 and not (suffix and reply.status == 404):
                raise ValueError("unexpected Libra2 node HTTP status")
            if reply.getheader("X-Libra2-Chain-Id") != "4":
                raise ValueError("expected a chain-4 node")
            meta = {
                "chain_id": 4,
                "epoch": _u64(reply.getheader("X-Libra2-Epoch")),
                "ledger_version": _u64(reply.getheader("X-Libra2-Ledger-Version")),
                "assurance": "unverified_rest_observation",
                "finality_verified": False,
            }
            if reply.headers.get_content_type() != "application/json":
                raise ValueError("expected a JSON node response")
            if reply.length is not None and reply.length > _LIMIT:
                raise ValueError("Libra2 response exceeds limit")
            raw = reply.read(_LIMIT + 1)
            if len(raw) > _LIMIT or reply.length:
                raise ValueError("oversized or incomplete Libra2 response")
            obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                             parse_constant=_reject_constant)
            if not isinstance(obj, dict):
                raise ValueError("invalid Libra2 node response")
            return meta, reply.status, obj
    except (HTTPException, OSError, RecursionError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("unavailable or malformed Libra2 response") from error
    finally:
        conn.close()


def network(base: str) -> dict:
    """Return a cross-checked index observation, never a trust anchor."""
    meta, _, data = _read(base, "")
    if type(data.get("chain_id")) is not int or any(
        data.get(key) != meta[key] for key in ("chain_id", "epoch", "ledger_version")
    ):
        raise ValueError("index and ledger headers disagree")
    return {**meta, "block_height": _u64(data.get("block_height")),
            "ledger_timestamp": _u64(data.get("ledger_timestamp"))}


def observe(base: str, tx_hash: str) -> dict:
    """Observe a user transaction. An unknown hash is never evidence of cancellation."""
    if not isinstance(tx_hash, str) or not _HASH.fullmatch(tx_hash):
        raise ValueError("expected 0x followed by 64 lowercase hex digits")
    meta, status, data = _read(base, "/transactions/by_hash/" + tx_hash)
    meta["tx_hash"] = tx_hash
    if status == 404:
        if data.get("error_code") != "transaction_not_found":
            raise ValueError("unexpected node error")
        return {**meta, "status": "unknown"}
    if data.get("hash") != tx_hash:
        raise ValueError("node returned another transaction")
    if data.get("type") == "pending_transaction":
        return {**meta, "status": "pending"}
    if data.get("type") != "user_transaction" or type(data.get("success")) is not bool:
        raise ValueError("invalid user transaction")
    version = _u64(data.get("version"))
    if int(version) > int(meta["ledger_version"]):
        raise ValueError("transaction version ahead of ledger")
    root = data.get("accumulator_root_hash")
    if not isinstance(root, str) or not _HASH.fullmatch(root):
        raise ValueError("invalid accumulator root")
    return {
        **meta,
        "status": "success" if data["success"] else "execution_failure",
        "version": version,
        "accumulator_root_hash": root,
        # Neither a service payment nor a net LBT charge after storage refunds.
        "gas": {"gas_used": _u64(data.get("gas_used")),
                "gas_unit_price": _u64(data.get("gas_unit_price"))},
    }
