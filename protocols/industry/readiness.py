"""No network. Check a proposed separation of duties, without certifying operators."""

import json
from pathlib import Path
import sys


def inventory(m):
    if set(m) != {"consent", "waypointVerified", "stopTested", "actors"}:
        raise ValueError("inventory fields")
    actors = m["actors"]
    if not isinstance(actors, dict) or set(actors) != {
        "buyer",
        "prime",
        "shop",
        "backup",
        "registry",
        "steward",
        "keeper",
        *(f"seat{i}" for i in range(7)),
    }:
        raise ValueError("roles")
    missing = [
        k for k in ("consent", "waypointVerified", "stopTested") if m[k] is not True
    ]
    for field in ("administrator", "host", "custody", "failureDomain"):
        values = []
        for actor in actors.values():
            if set(actor) != {"administrator", "host", "custody", "failureDomain"}:
                raise ValueError("actor fields")
            v = actor[field]
            if type(v) != str or not v.strip() or len(v) > 80:
                raise ValueError(field)
            values.append(v.strip().casefold())
        if len(set(values)) != len(values):
            missing.append("shared " + field)
    return missing


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if path.is_symlink() or path.stat().st_size > 65536:
        raise ValueError("inventory")
    missing = inventory(json.loads(path.read_bytes()))
    print(
        json.dumps(
            dict(
                incomplete=missing,
                attestation="unverified",
                evidence="self-report only",
            )
        )
    )
    sys.exit(3 if missing else 0)
