"""Reopen all seven databases, compare proofs and replay the contract."""

from pathlib import Path
import sys
from replay import verify

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "factory"))
import lab

lab.EXE = lab.BIN / "production"
if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("checks required")
    d = Path(sys.argv[1]).resolve()
    assert d.parent == lab.R.resolve() and d.name.startswith("joint-")
    lab.audit(d)
    print(d.name, verify(d))
