"""Agent-authorized retransmission of a previously signed Genesis IX outbox entry."""
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
from pathlib import Path

from . import native, wallet
from .codec import decode


def _file(folder, name, limit):
    f = folder / name
    if f.is_symlink() or not f.is_file():
        raise ValueError("missing signed outbox")
    with f.open("rb") as stream:
        data = stream.read(limit+1)
    if not 0 < len(data) <= limit:
        raise ValueError("outbox size")
    return data


class Relay:
    """Supervisor mounts a key-free outbox copy, never an arbitrary client path."""
    def __init__(self, base, directory, pin):
        self.folder = Path(directory)
        self.base, self.pin = base, pin
        match = native._BASE.fullmatch(base)
        if (not match or int(match[1]) > 65535 or not wallet.HEX.fullmatch(pin)
                or self.folder.is_symlink() or not self.folder.is_dir()):
            raise ValueError("invalid relay configuration")
        self.port = int(match[1])
        self._check()

    def _check(self):
        cfg = decode(_file(self.folder, "deployment.json", 65536))
        if ((self.folder/"keys").exists() or cfg["anchor"]["chain"] != 4
                or cfg["api"] != f"127.0.0.1:{self.port}"
                or decode(_file(self.folder, "pin.json", 256)) != self.pin):
            raise ValueError("unexpected IX operator configuration")

    def submit(self, args):
        self._check()
        if (set(args) != {"revision", "tx_hash", "bcs_sha256", "native_pin"}
                or type(args["revision"]) is not int or not 1 <= args["revision"] <= 256
                or args["native_pin"] != self.pin or not native._HASH.fullmatch(args["tx_hash"])
                or not wallet.HEX.fullmatch(args["bcs_sha256"])):
            raise ValueError("outbox fields")
        rev = args["revision"]
        data = _file(self.folder, f"signed-{rev}.bcs", 65536)
        hint = decode(_file(self.folder, f"tx-{rev}.json", 256))
        if (sha256(data).hexdigest() != args["bcs_sha256"] or type(hint) is not list
                or hint != [0, args["tx_hash"]] or type(hint[0]) is not int):
            raise ValueError("different signed bytes")
        native.network(self.base)  # check the local API before any retransmission
        conn = HTTPConnection("127.0.0.1", self.port, timeout=3)
        status = "UNKNOWN"
        try:
            conn.request("POST", "/v1/transactions", data, {
                "Content-Type": "application/x.libra2.signed_transaction+bcs",
                "Accept": "application/json"})
            with conn.getresponse() as response:
                if response.status == 202 and response.getheader("X-Libra2-Chain-Id") == "4":
                    reply = decode(response.read(65537))
                    if (isinstance(reply, dict) and reply.get("hash") == args["tx_hash"]
                            and reply.get("type", "pending_transaction") == "pending_transaction"):
                        status = "SUBMITTED"
        except (OSError, HTTPException, ValueError, RecursionError):
            pass  # Sending bytes and receiving the response are independent events.
        finally:
            conn.close()
        return {"status": status, "tx_hash": args["tx_hash"], "revision": rev,
                "finality_verified": False, "assurance": "relay_only"}
