"""AgentBFT local receipt simulator for ALink.

Seven lab signers use separate Ed25519 keys and a durable vote table on one
trusted host. This checks a pinned local quorum only. It is not Libra2's
native BFT protocol, a ledger inclusion proof or evidence of independent
operators. Storage rollback and a dishonest host are outside this model.
"""

import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from .codec import canonical, decode, digest

SCHEME = "agentbft-lab-v1"
SEATS, POWER, THRESHOLD = 7, 10, 47
DOMAIN = "ALink/agentbft/"


def schedule(history=None, cycle=0):
    """A deterministic policy baseline, not a learned model or real election.

    Callers must agree on the certified checkpoint supplying seven scores in
    basis points. Every seat gets exactly one turn. None means rotation.
    """
    if type(cycle) is not int or cycle < 0:
        raise ValueError("invalid cycle")
    if history is None:
        history = [0] * SEATS
    if (type(history) not in (tuple, list) or len(history) != SEATS
            or any(type(x) is not int or not 0 <= x <= 10_000 for x in history)):
        raise ValueError("expected one bounded integer per seat")
    return sorted(range(SEATS), key=lambda i: (-history[i], (i - cycle) % SEATS))


def _hex(x, n=64):
    return type(x) is str and len(x) == n and re.fullmatch("[0-9a-f]+", x) is not None


def _valid_registry(reg):
    return (type(reg) is dict and set(reg) == {"scheme", "keys", "power", "threshold"}
            and reg["scheme"] == SCHEME
            and type(reg["power"]) is int and reg["power"] == POWER
            and type(reg["threshold"]) is int and reg["threshold"] == THRESHOLD
            and type(reg["keys"]) is list and len(reg["keys"]) == SEATS
            and all(_hex(k) for k in reg["keys"]) and len(set(reg["keys"])) == SEATS)


def _write_new(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def create_committee(root: Path) -> dict:
    """Provision once. A partial initialization requires a new disposable root."""
    folder = Path(root) / "abft"
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    keys = []
    for seat in range(SEATS):
        sk = Ed25519PrivateKey.generate()
        _write_new(folder / f"seat-{seat}.key", sk.private_bytes_raw())
        keys.append(sk.public_key().public_bytes_raw().hex())
    reg = {"scheme": SCHEME, "keys": keys, "power": POWER, "threshold": THRESHOLD}
    path = folder / "votes.sqlite3"
    _write_new(path, b"")
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE anchor (id TEXT PRIMARY KEY)")
        db.execute("INSERT INTO anchor VALUES (?)", (digest(DOMAIN + "committee/v1", reg),))
        db.execute("""CREATE TABLE votes (
            deployment TEXT NOT NULL, height INTEGER NOT NULL, seat INTEGER NOT NULL,
            statement_id TEXT NOT NULL, PRIMARY KEY (deployment, height, seat))""")
        db.commit()
    _write_new(folder / "registry.json", canonical(reg))
    return reg


def load_committee(root: Path) -> dict:
    """Read public material only. An independent verifier pins its own copy."""
    reg = decode((Path(root) / "abft" / "registry.json").read_bytes())
    if not _valid_registry(reg):
        raise ValueError("invalid committee registry")
    return reg


def _header(reg, statement):
    if (type(statement) is not dict or not _hex(statement.get("deployment"))
            or not _hex(statement.get("parent")) or type(statement.get("height")) is not int
            or not 0 <= statement["height"] < 2**63):
        raise ValueError("invalid lab statement")
    return {"scheme": SCHEME, "committee_id": digest(DOMAIN + "committee/v1", reg),
            "statement_id": digest(DOMAIN + "statement/v1", statement)}


def _message(header, seat):
    return canonical([DOMAIN + "vote/v1", header, seat])


def available(root: Path, registry: dict, voters):
    """Identify responsive local seats without replacing lost credentials."""
    if (not _valid_registry(registry)
            or any(type(i) is not int or not 0 <= i < SEATS for i in voters)
            or len(set(voters)) != len(voters)):
        raise ValueError("invalid local seats")
    ready = []
    for seat in voters:
        path = Path(root) / "abft" / f"seat-{seat}.key"
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
                continue
            key = Ed25519PrivateKey.from_private_bytes(path.read_bytes())
            if key.public_key().public_bytes_raw().hex() == registry["keys"][seat]:
                ready.append(seat)
        except (OSError, ValueError):
            continue
    return ready


def certify(root: Path, statement: dict, voters=range(SEATS)) -> dict:
    """Reserve votes durably before signing. Same-statement retries are safe."""
    seats = list(voters)
    if (not THRESHOLD <= len(seats) * POWER <= SEATS * POWER
            or any(type(i) is not int or not 0 <= i < SEATS for i in seats)
            or len(set(seats)) != len(seats)):
        raise ValueError("expected a quorum of distinct seats")
    folder = Path(root) / "abft"
    reg = load_committee(root)
    # The journal slot and signed digest must describe the same snapshot.
    statement = decode(canonical(statement))
    header = _header(reg, statement)
    keys = {}
    for seat in sorted(seats):
        path = folder / f"seat-{seat}.key"
        if not path.is_file() or path.is_symlink():
            raise ValueError("missing seat key")
        sk = Ed25519PrivateKey.from_private_bytes(path.read_bytes())
        if sk.public_key().public_bytes_raw().hex() != reg["keys"][seat]:
            raise ValueError("seat key mismatch")
        keys[seat] = sk

    # Never recreate a missing vote database. A conflicting concurrent call
    # cannot sign even one vote because the entire batch is reserved together.
    uri = (folder / "votes.sqlite3").absolute().as_uri() + "?mode=rw"
    label = (statement["deployment"], statement["height"])
    sid = header["statement_id"]
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=10)) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA fullfsync=ON")
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT id FROM anchor").fetchall() != [(header["committee_id"],)]:
                raise ValueError("committee anchor mismatch")
            for seat in keys:
                pos = (*label, seat)
                db.execute("INSERT OR IGNORE INTO votes VALUES (?,?,?,?)", (*pos, sid))
                prior = db.execute(
                    "SELECT statement_id FROM votes WHERE deployment=? AND height=? AND seat=?",
                    pos,
                ).fetchone()
                if prior != (sid,):
                    raise ValueError("conflicting lab vote")
            db.commit()
    except sqlite3.Error as exc:
        raise ValueError("vote journal unavailable") from exc
    votes = [{"seat": i, "signature": sk.sign(_message(header, i)).hex()}
             for i, sk in keys.items()]
    return {**header, "votes": votes}


def verify(committee: dict, statement: dict, certificate: dict) -> bool:
    """Verify the exact statement against a separately trusted public registry."""
    if not _valid_registry(committee) or type(certificate) is not dict:
        return False
    try:
        header = _header(committee, statement)
        if (set(certificate) != set(header) | {"votes"}
                or any(certificate[k] != v for k, v in header.items())):
            return False
        votes = certificate["votes"]
        if type(votes) is not list or not THRESHOLD <= len(votes) * POWER <= SEATS * POWER:
            return False
        previous = -1
        for vote in votes:
            if type(vote) is not dict or set(vote) != {"seat", "signature"}:
                return False
            seat, signature = vote["seat"], vote["signature"]
            if (type(seat) is not int or not previous < seat < SEATS
                    or not _hex(signature, 128)):
                return False
            key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(committee["keys"][seat]))
            key.verify(bytes.fromhex(signature), _message(header, seat))
            previous = seat
        return True
    except (InvalidSignature, ValueError, TypeError, OverflowError, RecursionError):
        return False
