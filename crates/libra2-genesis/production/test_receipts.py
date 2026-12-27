"""Check a completed demo without modifying its receipts or opening wallets."""

import copy
import json
from pathlib import Path
import shutil
import sys
import tempfile
from nacl.exceptions import BadSignatureError
from replay import read, verify


def negatives(source):
    assert verify(source) == 10
    original = read(source / "proof.json")
    tests = [
        ("wrong total", lambda e: e[-1]["book"]["cash"].__setitem__(0, 200)),
        (
            "reissued stock",
            lambda e: e[4]["book"]["inventory"]["stock"].__setitem__(1, 0),
        ),
        ("duplicate receipt", lambda e: e.insert(6, e[5])),
        ("missing approval", lambda e: e[3]["packet"][1].pop()),
        ("wrong network", lambda e: e[3]["packet"][0].__setitem__(0, "00" * 32)),
        ("substituted signer", lambda e: e[3]["packet"][1].reverse()),
        ("expired hold", lambda e: e[3].__setitem__("time_us", e[3]["packet"][0][5])),
        (
            "inflated quota",
            lambda e: e[4]["book"]["members"][2].update(calls=0, until=900),
        ),
        ("inflated authority", lambda e: e[4]["book"]["delegates"].append(0)),
    ]
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        for path in [
            source / "deployment.json",
            *source.glob("s*-done-*.json"),
            *source.glob("s*-done-0-?"),
        ]:
            shutil.copyfile(path, tmp / path.name)
        for label, mutate in tests:
            data = copy.deepcopy(original)
            mutate(data[0]["events"])
            (tmp / "proof.json").write_text(json.dumps(data))
            try:
                verify(tmp)
            except (AssertionError, BadSignatureError):
                print("rejected", label)
            else:
                raise AssertionError(label)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("checks required")
    negatives(Path(sys.argv[1]))
