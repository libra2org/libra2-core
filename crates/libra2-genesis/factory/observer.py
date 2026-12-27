"""Disposable, unsigned observer. Its restart cannot issue transactions."""

import json, sys, time, urllib.request
from pathlib import Path

d = Path(sys.argv[1])
api = json.loads((d / "endpoint").read_text())
assert api.startswith("127.0.0.1:")
while True:
    try:
        with urllib.request.urlopen(
            "http://" + api + "/v1/accounts/0x1/resource/0x1::genesis_v2::Profile",
            timeout=1,
        ) as f:
            book = json.load(f)["data"]
        p = d / "next"
        p.write_text(json.dumps(book))
        p.replace(d / "latest")
    except OSError:
        pass
    time.sleep(0.15)
