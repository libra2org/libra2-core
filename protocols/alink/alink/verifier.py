"""Key-free ALink adapter for the trusted local Genesis IX proof client."""
import os
from pathlib import Path
import re
import subprocess

from . import native, wallet
from .codec import canonical, decode


class ProofClient:
    """The supervisor installs and pins the binary, watch directory and anchors.

    No untrusted RPC field can become a path, URL, executable or mode. The
    native client authenticates ledger signatures, inclusion and the write.
    """
    def __init__(self, binary, watch, pin, waypoint):
        self.binary, self.watch = Path(binary), Path(watch)
        self.pin, self.waypoint = pin, waypoint
        if (not self.binary.is_absolute() or self.binary.is_symlink()
                or not self.binary.is_file() or not os.access(self.binary, os.X_OK)
                or self.binary.stat().st_mode & 0o022
                or not self.watch.is_absolute() or self.watch.is_symlink()
                or not self.watch.is_dir() or self.watch.stat().st_mode & 0o077
                or (self.watch / "keys").exists()
                or not wallet.HEX.fullmatch(pin)
                or not re.fullmatch(r"(0|[1-9][0-9]{0,19}):[0-9a-f]{64}", waypoint)):
            raise ValueError("invalid trusted verifier configuration")
        native._u64(waypoint.split(":")[0])

    def verify(self, args):
        if (set(args) != {"revision", "tx_hash", "native_pin"}
                or type(args["revision"]) is not int or not 1 <= args["revision"] <= 256
                or args["native_pin"] != self.pin or type(args["tx_hash"]) is not str
                or not native._HASH.fullmatch(args["tx_hash"])):
            raise ValueError("invalid receipt selector")
        command = [str(self.binary), "verify-receipt", str(self.watch), self.pin,
                   self.waypoint, str(args["revision"]), args["tx_hash"]]
        try:
            check = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, check=True, timeout=30)
        except (subprocess.SubprocessError, OSError):
            raise ValueError("native proof unavailable") from None
        if len(check.stdout) > 4096:
            raise ValueError("oversized proof summary")
        receipt = decode(check.stdout)
        if (type(receipt) is not dict or "version" not in receipt
                or native._u64(receipt["version"]) == "0"):
            raise ValueError("invalid proof summary")
        expected = {**args, "status": "VERIFIED_EXECUTION", "waypoint": self.waypoint,
                    "version": receipt["version"], "chain_id": 4}
        if canonical(receipt) != canonical(expected):
            raise ValueError("proof selector mismatch")
        return {**expected, "assurance": "genesis_ix_profile_write",
                "verified_by": "local_evolution", "finality_verified": True}
