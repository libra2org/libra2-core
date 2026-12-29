"""Local asynchronous plant or custody queue. The worker supplies finalized rights.

Every event is a separate durable transaction unless the worker already has
a transaction, in which case the caller commits the event and its own journal
together. There is no API to clear a fence or erase an effect.
"""

import hashlib
import json
import sqlite3
from contextlib import contextmanager


_PATH = ("admit", "deliver", "start", "effect", "complete", "observe", "ack")
_PHASES = (
    "missing",
    "admitted",
    "delivered",
    "started",
    "effected",
    "completed",
    "observed",
    "acknowledged",
)
_FENCED = -1


def _vector(row, length):
    return (
        type(row) is list
        and len(row) == length
        and all(type(x) is int and 0 <= x <= 65535 for x in row)
    )


def _step(records, floors, event):
    """Apply one validated command. A no-op must never enqueue another effect."""
    if type(event) is not list:
        raise ValueError("invalid event")
    if len(event) == 3 and event[0] == "rotate":
        _, supplier, gen = event
        if not _vector(event[1:], 2) or supplier not in (1, 2, 3, 4):
            raise ValueError("invalid supplier generation")
        old = floors.get(supplier, 0)
        if gen < old:
            raise ValueError("cannot undo rotation")
        floors[supplier] = gen
        return gen, gen != old
    if len(event) != 4:
        raise ValueError("wrong number of fields")
    action, t, permit, attempt = event
    if (
        not _vector(t, 10)
        or not _vector(permit, 4)
        or not permit[0]
        or type(attempt) is not int
        or attempt not in (1, 2)
        or t[0] >= 32
    ):
        raise ValueError("invalid execution command")
    _, gen, tick, supplier = permit
    elapsed = tick - t[5]
    if attempt == 1:
        if supplier != 1 or elapsed not in (0, 1):
            raise ValueError("invalid primary permit")
    elif supplier not in (2, 3, 4) or not t[9] or elapsed not in (3, 4):
        raise ValueError("invalid standby permit")
    if action in ("admit", "deliver", "start", "effect") and gen < floors.get(
        supplier, 0
    ):
        raise ValueError("retired supplier generation")
    key = (t[0], attempt)
    old_t, old_permit, phase = records.get(key, (t, permit, 0))
    if (old_t, old_permit) != (t, permit):
        raise ValueError("different terms, revision, generation, tick or supplier")
    if attempt == 2:
        first = records.get((t[0], 1))
        if (
            not first
            or first[2] != _FENCED
            or first[0] != t
            or permit[0] <= first[1][0]
        ):
            raise ValueError("replacement requires prior local fence and new permit")

    if action == "status":
        return phase, False
    if action == "fence":
        if phase == _FENCED:
            return phase, False
        if phase not in (1, 2):
            raise ValueError("no admission, started work or retained effect")
        # Remove the sole pending command AND install the permanent fence in
        # one transaction. Delivered work still needs a separate start.
        new = _FENCED
    elif action in _PATH:
        if phase == _FENCED:
            raise ValueError("closed resource generation")
        new = 1 + _PATH.index(action)
        if new <= phase:
            return phase, False
        if new != phase + 1:
            raise ValueError("missing prerequisite")
    else:
        raise ValueError("unknown execution action")
    if action == "admit":
        floors[supplier] = gen
    records[key] = t, permit, new
    return new, True


def _encode(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False)


class Queue:
    """One database per deployment and role. Reopen without re-provisioning."""

    def __init__(self, db, role, net):
        if role not in ("plant", "custody") or type(net) is not str or not net:
            raise ValueError("wrong queue principal")
        self.db, self.role, self.net = db, role, net
        self.anchor = hashlib.sha256(
            _encode(["Libra2/070/queue", role, net]).encode()
        ).digest()

    @contextmanager
    def _transaction(self, write):
        # A standalone mutation must take the writer lock BEFORE the state read.
        # A caller's transaction (including its other effects) belongs to it.
        db = self.db
        try:
            outer = db.in_transaction
            if outer:
                db.execute("SAVEPOINT queue_event")
            else:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield
                db.execute("RELEASE queue_event" if outer else "COMMIT")
            except BaseException:
                if outer:
                    db.execute("ROLLBACK TO queue_event")
                    db.execute("RELEASE queue_event")
                elif db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        except sqlite3.DatabaseError as error:
            raise ValueError("queue database unavailable or incomplete") from error

    def provision(self):
        """Install an empty queue exactly once, only at trusted deployment setup."""
        with self._transaction(True):
            self.db.execute(
                "CREATE TABLE queue_root(id INTEGER PRIMARY KEY CHECK(id=1),"
                " role TEXT NOT NULL, net TEXT NOT NULL, n INTEGER NOT NULL, head BLOB NOT NULL)"
            )
            self.db.execute(
                "CREATE TABLE queue_log(seq INTEGER PRIMARY KEY, event TEXT NOT NULL)"
            )
            self.db.execute(
                "INSERT INTO queue_root VALUES(1,?,?,0,?)",
                (self.role, self.net, self.anchor),
            )

    def _load(self):
        root = self.db.execute(
            "SELECT role,net,n,head FROM queue_root WHERE id=1"
        ).fetchone()
        if not root or tuple(root[:2]) != (self.role, self.net):
            raise ValueError("queue identity unavailable")
        head = self.anchor
        records, floors, log = {}, {}, []
        for seq, msg in self.db.execute("SELECT seq,event FROM queue_log ORDER BY seq"):
            if seq != len(log) + 1 or type(msg) is not str:
                raise ValueError("incomplete queue journal")
            event = json.loads(msg)
            if not _step(records, floors, event)[1]:
                raise ValueError("invalid queue journal")
            head = hashlib.sha256(head + msg.encode()).digest()
            log.append(event)
        if (len(log), head) != tuple(root[2:]):
            raise ValueError("queue history does not match head")
        return records, floors, log, head

    def history(self):
        """Recover all and only committed state changes, in local commit order."""
        with self._transaction(False):
            return self._load()[2]

    def _commit(self, event):
        with self._transaction(event[0] != "status"):
            records, floors, log, head = self._load()
            result, changed = _step(records, floors, event)
            if changed:
                msg = _encode(event)
                self.db.execute(
                    "INSERT INTO queue_log VALUES(?,?)", (len(log) + 1, msg)
                )
                self.db.execute(
                    "UPDATE queue_root SET n=n+1,head=? WHERE id=1",
                    (hashlib.sha256(head + msg.encode()).digest(),),
                )
            return result, changed

    def rotate(self, supplier, generation):
        """Import a finalized generation change, never a planner suggestion."""
        return self._commit(["rotate", supplier, generation])[0]

    def event(self, action, t, permit, attempt):
        phase, changed = self._commit([action, t, permit, attempt])
        return dict(
            phase="fenced" if phase == _FENCED else _PHASES[phase],
            pending=int(phase in (1, 2)),
            started=phase >= 3,
            effects=int(phase >= 4),
            complete=phase >= 5,
            observed=phase >= 6,
            ack=phase >= 7,
            fenced=phase == _FENCED,
            duplicate=action != "status" and not changed,
            generation=permit[1],
            attempt=attempt,
            supplier=permit[3],
        )
