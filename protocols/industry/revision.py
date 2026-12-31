"""Select the exact published Move source for read-only historical rebuilds."""

import hashlib
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ORIGINAL = "080e03313d78833e3fbcf1883ab915cf32f521c5de403b63f20611808ea85521"
GUARDED = "05e57bc4e8fd20d0926683ed119e7c48e6be36a24545c1874905444a2d050ff7"
PATH = "workshop/sources/industry.move"


def material(expected):
    if expected == GUARDED:
        raw = (HERE / PATH).read_bytes()
    elif expected == ORIGINAL:
        # Fixed local object only. No user-supplied Git arguments or network fetch.
        raw = subprocess.check_output(
            [
                "git",
                "--no-replace-objects",
                "show",
                "c8aed2fd90ac72f7585046b6e8c60d4a9846cf95:protocols/industry/" + PATH,
            ],
            cwd=HERE,
            env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0"),
        )
    else:
        raise ValueError("unknown industry revision")
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("source digest mismatch")
    return raw
