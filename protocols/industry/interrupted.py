"""Private fault adapter for the chain-4 Python SDK, never a signing service."""

import hashlib
import json
import os
from pathlib import Path
import signal
import sys

PHASES = ("signed", "submitted", "final")


def transaction(raw):
    tag = hashlib.sha3_256(b"LIBRA::Transaction").digest()
    return hashlib.sha3_256(tag + b"\0" + raw).hexdigest()


def main(phase):
    from examples import agent_ops

    if phase not in PHASES:
        raise ValueError("unknown fault")
    marker = Path("crash-" + phase + ".json")
    pending = Path("pending.json")
    if marker.exists():
        # On the second endpoint require the precise original durable intent.
        saved = json.loads(marker.read_bytes())
        prior = json.loads(pending.read_bytes())
        if saved["hash"] != transaction(bytes.fromhex(prior["raw"])) or prior[
            "q"
        ] != json.loads(Path("authorized.json").read_bytes()):
            raise ValueError("unreconciled authorization")
        agent_ops.main()
        return

    request = agent_ops.urlopen

    def die():
        prior = json.loads(pending.read_bytes())
        with marker.open("x") as f:
            json.dump(
                dict(phase=phase, hash=transaction(bytes.fromhex(prior["raw"]))), f
            )
            f.flush()
            os.fsync(f.fileno())
        os.kill(os.getpid(), signal.SIGKILL)

    def interrupted(req, *args, **kwargs):
        post = getattr(req, "data", None) is not None
        if post and phase == "signed":
            die()
        response = request(req, *args, **kwargs)
        if post and phase == "submitted":
            die()
        return response

    agent_ops.urlopen = interrupted
    agent_ops.main()
    if phase == "final":
        die()


if __name__ == "__main__":
    main(sys.argv[1])
