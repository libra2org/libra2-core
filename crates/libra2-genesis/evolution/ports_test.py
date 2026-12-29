"""Check the loopback addresses actually embedded by the IX genesis builder."""

from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import re
import socket
import subprocess
from network import L, V, EXE, sandbox, Cell
from ports import assign


def addresses(root):
    peers = []
    for i in range(7):
        text = (root / "nodes" / str(i) / "node.yaml").read_text()
        found = re.findall(r"listen_address: /ip4/127\.0\.0\.1/tcp/(\d+)", text)
        assert len(found) == 3 and text.count("listen_address:") == 3
        peers.extend(map(int, found))
    assert len(set(peers)) == 21 and all(38000 <= n < 48000 for n in peers)
    return peers


def test_ports():
    # Exercise ordinary key creation and setup, without launching validators.
    # All test listeners close before discarding the temporary directory.
    with TemporaryDirectory(dir=V / "private") as path:
        root = Path(path)
        for name in (
            "owner0",
            "owner1",
            "owner2",
            "plant",
            "consumer",
            "issuer",
            "clock",
            "custody",
            "owner3",
            "owner4",
        ):
            Cell.create(SimpleNamespace(d=root), name)
        subprocess.run(
            sandbox(L / "loopback.sb", EXE, "setup", root),
            check=True,
            timeout=180,
        )
        original = addresses(root)
        assign(root)
        assert addresses(root) == original
        with ExitStack() as stack:
            for port in original:
                listener = stack.enter_context(socket.socket())
                listener.bind(("127.0.0.1", port))
        print("PASS 21 distinct peer listeners below the Darwin ephemeral range")


if __name__ == "__main__":
    test_ports()
