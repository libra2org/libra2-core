"""Durable, deny-on-ambiguity one-use guard for the private reservation wallet.

Only native enforcement can protect against a different wallet or restored storage.
The guard never releases a right when the status of a signature is unknown.
"""

import sqlite3, json
from effects import effect, commit, check, wire


def hold(db, market, terms, expected):
    e = effect(market, terms)
    check(commit(e) == expected, "proposal changed")
    sql = sqlite3.connect(db, timeout=10, isolation_level=None)
    try:
        sql.execute("pragma synchronous=FULL")
        sql.execute("begin immediate")
        sql.execute(
            "create table if not exists authorizations(deployment text, principal text, material integer, worker text, seq text, gross integer, commitment text unique, proposal text, primary key(deployment,principal,material), unique(deployment,worker,seq))"
        )
        pin = terms["pin"]
        root = terms["root"]
        # This candidate never subtracts unresolved duties. A later snapshot can
        # include earlier reservations, so the bound can conservatively over-refuse.
        count, used = sql.execute(
            "select count(*),coalesce(sum(gross),0) from authorizations where deployment=? and principal=?",
            (pin, root),
        ).fetchone()
        (shared,) = sql.execute(
            "select coalesce(sum(gross),0) from authorizations where deployment=?",
            (pin,),
        ).fetchone()
        check(
            count < 2 and used <= e["rootLeft"] and shared <= e["groupLeft"],
            "pending authority",
        )
        sql.execute(
            "insert into authorizations values (?,?,?,?,?,?,?,?)",
            (
                pin,
                root,
                terms["lot"],
                terms["worker"],
                str(terms["sequence"]),
                e["lock"],
                expected,
                wire(e),
            ),
        )
        sql.execute("commit")
        return expected
    except sqlite3.IntegrityError as err:
        raise ValueError("already encumbered") from err
    finally:
        sql.close()


def inspect(db):
    sql = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        rows = sql.execute(
            "select commitment,proposal from authorizations order by rowid"
        ).fetchall()
        values = []
        for digest, s in rows:
            e = json.loads(s)
            check(commit(e) == digest)
            values.append(e)
        return values
    finally:
        sql.close()


def concurrency():
    from conformance import vectors
    from concurrent.futures import ThreadPoolExecutor
    import tempfile
    from pathlib import Path

    m, t = vectors()
    expected = commit(effect(m, t))
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "wallet.db"

        def attempt(n):
            try:
                hold(db, m, t, expected)
                return 1
            except ValueError:
                return 0

        with ThreadPoolExecutor(4) as pool:
            check(sum(pool.map(attempt, range(8))) == 1)
        check(len(inspect(db)) == 1 and attempt(9) == 0)
        return dict(submissions=8, accepted=1, restartRetry="refused")
