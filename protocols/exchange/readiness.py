"""Read-only barrier before collecting a restarted seven-seat deployment."""

from http.client import HTTPException
from urllib.error import HTTPError


def caught_up(read, last_receipt):
    # Restarting listeners can disappear between two GETs. Discard the entire
    # partial sample. The caller owns the deadline and checks child exit codes.
    try:
        views = [read(i) for i in range(7)]
    except HTTPError:
        raise
    except (OSError, HTTPException):
        return False
    if any(v["chain_id"] != 4 for v in views):
        raise ValueError("unexpected validator chain")
    return all(int(v["ledger_version"]) > last_receipt + 6 and int(v["epoch"]) >= 4 for v in views)
