"""Public offer calculations, selected by local implementation."""

import json
import os
import subprocess
import sys
from pathlib import Path


def evaluate(language, fields):
    root = Path(__file__).resolve().parents[3]
    commands = {
        "rust": [str(Path(os.environ.get("V", root.parent)) / "fed/debug/stranger")],
        "python": [
            sys.executable,
            "-B",
            str(root / "libra2-python-sdk/examples/stranger.py"),
        ],
        "typescript": [
            os.environ["NODE"],
            "--experimental-strip-types",
            str(root / "libra2-ts-sdk/examples/stranger.mts"),
        ],
    }
    output = subprocess.run(
        commands[language] + fields, capture_output=True, timeout=35
    )
    if output.returncode:
        raise ValueError("invalid offer")
    return json.loads(output.stdout)
