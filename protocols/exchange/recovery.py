"""Read-only recovery from verified native history. No hash lookup or gateway access.

The trusted caller must obtain the prefix from the database verifier (v130-audit).
This module never treats absence or partial evidence as a release.
"""

import sqlite3, time, concurrent.futures as cf, copy, tempfile
from accounting import check, wire, digest, Ed25519PublicKey, load


def resolve(public, peer, ticket, users, now):
    """Prefer a verified settlement even if the delegate has since been replaced."""
    t = ticket["body"]
    b = t["data"]
    owner = b["owner"]
    check(peer == b["spare"] == "spare" + b["buyer"][-1] and owner == "wallet" + b["buyer"][-1])
    check(
        b["buyer"] in public["buyers"]
        and t["actor"] == owner
        and t["domain"] == public["domain"]
        and t["kind"] == "ticket"
        and now < t["expires"]
    )
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(public["peers"][owner]["key"])).verify(
        bytes.fromhex(ticket["signature"]), wire(t)
    )
    org = public["addresses"][owner][2:]
    key = "20" + b["id"]
    term = "20" + b["terms"]
    state = "unknown"
    version = -1
    num = lambda v: int.from_bytes(bytes.fromhex(v), "little")
    for row in users:
        check(row["version"] > version, "reordered evidence")
        version = row["version"]
        if not row["success"] or row["module"] != public["target"][2:]:
            continue
        args = row["args"]
        f = row["function"]
        if not args or args[0] != org:
            continue
        if f == "reserve" and args[2] == key:
            check(
                state == "unknown"
                and num(args[1]) == b["generation"]
                and args[3] == term
                and num(args[8]) + num(args[9]) == b["amount"]
            )
            state = "held"
        if f not in ("deliver", "certify", "settle", "cancel") or args[1] != key:
            continue
        if f == "deliver":
            check(state == "held" and args[2] == term)
            artifact = args[3]
            state = "delivered"
        elif f == "certify":
            check(state == "delivered" and args[2] == artifact)
            state = "certified" if num(args[4]) else "disputed"
        elif f == "settle":
            check(state == "certified" and args[2] == term)
            state = "settled"
        else:
            check(state in ("held", "disputed"))
            state = "cancelled"
    return state


def drills(d):
    public = load(d, "public")
    users = load(d, "verified-users")
    frames = load(d, "dialogs")["buyer0"]
    ticket = next(
        r["body"]["result"]["pair"][1]["body"]["result"]
        for q, r in frames
        if q["body"]["method"] == "intent.authorize"
    )
    # Replay with the time of the original request. Never authorize new execution.
    then = ticket["body"]["expires"] - 600
    key = ticket["body"]["data"]["id"]
    end = next(
        i
        for i, t in enumerate(users)
        if t["success"] and t["function"] == "settle" and t["args"][1] == "20" + key
    )

    def read(rows=users, token=ticket, gateway="spare0", clock=then):
        return resolve(public, gateway, token, rows, clock)

    check(read([]) == "unknown" and read(users[:end]) == "certified" and read() == "settled")
    altered = copy.deepcopy(ticket)
    altered["body"]["data"]["amount"] += 1
    for case in [
        dict(token=altered),
        dict(gateway="spare1"),
        dict(clock=then + 600),
        dict(rows=list(reversed(users))),
        dict(rows=users + [users[end]]),
    ]:
        try:
            read(**case)
        except Exception:
            continue
        raise ValueError("recovery accepted conflicting facts")
    with tempfile.TemporaryDirectory() as tmp:

        def apply(_):
            # Two recovery workers on the consumer independently reconstruct and
            # attempt to append to its local queue. They share no gateway state.
            check(read() == "settled")
            conn = sqlite3.connect(tmp + "/consumer.sqlite")
            try:
                with conn:
                    conn.execute("create table if not exists queue(id text primary key)")
                    return conn.execute("insert or ignore into queue values (?)", (key,)).rowcount
            finally:
                conn.close()

        with cf.ThreadPoolExecutor(2) as pool:
            check(sum(pool.map(apply, range(2))) == 1)
        check(apply(2) == 0)
    return dict(
        missing="unknown", before="certified", after="settled", invalid=5, workers=2, applications=1
    )
