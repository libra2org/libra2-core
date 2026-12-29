"""Independent ALink JSON-RPC client. Only the Python standard library is needed."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Lock


class ResponseError(Exception):
    def __init__(self, error):
        self.code = error["code"]
        self.message = error["message"]
        self.data = error.get("data")
        super().__init__(self.message)


class Client:
    """One child process per app session. Always close or use as a context manager."""

    def __init__(self, root, *, timeout=10):
        self.timeout = timeout
        self._lock = Lock()
        self._n = 0
        self._child = subprocess.Popen(
            [sys.executable, "-m", "alink", "--state", str(Path(root).resolve())],
            cwd=Path(__file__).resolve().parent,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        )
        self._worker = ThreadPoolExecutor(max_workers=1)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self._worker.shutdown(wait=True)
        self._child.stdin.close()
        try:
            self._child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self._child.kill()
            self._child.wait()
        self._child.stdout.close()

    def _exchange(self, wire):
        self._child.stdin.write(wire)
        self._child.stdin.flush()
        line = self._child.stdout.readline(1_048_577)
        if not line.endswith(b"\n") or len(line) > 1_048_576:
            raise OSError("Missing or oversized ALink response")
        return json.loads(line.decode("utf-8"))

    def call(self, method, params=None):
        """Return the result or raise ResponseError. A transport error never implies cancellation."""
        with self._lock:
            self._n += 1
            data = {"jsonrpc": "2.0", "id": self._n, "method": method,
                    "params": {} if params is None else params}
            wire = (json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n").encode()
            if len(wire) > 65_536:
                raise ValueError("ALink request too large")
            try:
                msg = self._worker.submit(self._exchange, wire).result(self.timeout)
                if (type(msg) is not dict or msg.get("jsonrpc") != "2.0"
                        or type(msg.get("id")) is not int or msg["id"] != self._n
                        or ("result" in msg) == ("error" in msg)):
                    raise OSError("Unexpected ALink response")
            except (OSError, TimeoutError, ValueError, RecursionError):
                self._child.kill()
                self._child.wait()
                raise
            if "error" in msg:
                raise ResponseError(msg["error"])
            return msg["result"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Discover local ALink capabilities")
    parser.add_argument("--state", type=Path, required=True)
    with Client(parser.parse_args().state) as client:
        print(json.dumps(client.call("link.discover"), indent=2))
