"""Succession, controller loss, no-signer and five-of-seven quorum on the exit charter.

The XXII continuity scenarios run unchanged as regression controls, with only the charter
replaced by the immutable exit charter: ``failed`` (successor takes over and a supplier
is lost again), ``nosteward`` (no ratifying office), ``noheir`` (no precommitted successor)
and ``split`` (two seats lost, four hold, a fifth returns).
"""

import hashlib, secrets, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "standard"))
from effects import check
from lab22 import Industry, R


class ExitIndustry(Industry):
    def package_profile(self, package):
        shutil.copyfile(HERE / "workshop/sources/exit.move", package / "sources/industry.move")


if __name__ == "__main__":
    kind = sys.argv[1]
    check(kind in ("failed", "nosteward", "noheir", "split", "healthy"))
    seed = secrets.token_hex(32)
    with (R / "started").open("x") as f:
        print(hashlib.sha256(seed.encode()).hexdigest(), kind, file=f)
    ExitIndustry(kind, int(sys.argv[2]) if len(sys.argv) > 2 else 0).run(seed)
