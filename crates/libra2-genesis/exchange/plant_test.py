"""Executable reference, independent deployment replay and crash/race tests.

The reference models prerequisite facts, without the queue's SQL or phase
counter. audit_queue runs on the raw committed history and finalized job book.
The deployment auditor verifies native proofs and signatures separately.
"""

import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

if not __debug__:
    raise RuntimeError("checks must be enabled")

REQUIRES = {
    "admit": None,
    "deliver": "admit",
    "start": "deliver",
    "effect": "start",
    "complete": "effect",
    "observe": "complete",
    "ack": "observe",
}
LABELS = {
    "fence": "fenced",
    "ack": "acknowledged",
    "observe": "observed",
    "complete": "completed",
    "effect": "effected",
    "start": "started",
    "deliver": "delivered",
    "admit": "admitted",
}


def reference(facts, action, retired):
    """None denotes refusal. A replay returns the same set of facts."""
    if action == "status":
        return facts
    if action == "fence":
        if "admit" not in facts or "start" in facts:
            return None
    else:
        if action not in REQUIRES or "fence" in facts:
            return None
        if retired and action in ("admit", "deliver", "start", "effect"):
            return None
        need = REQUIRES[action]
        if need and need not in facts:
            return None
    return facts | {action}


def audit_queue(terminal, role, history, journal):
    """Check one independently retained ordering against certified native outcomes."""
    assert role in ("plant", "custody")
    assert type(history) is list and type(journal) is list
    jobs = {j["terms"][0]: j for j in terminal["jobs"]}
    assert len(jobs) == len(terminal["jobs"])
    current = [0] * len(terminal["generation"])
    seen = {}
    for row in history:
        assert type(row) is list and row
        if row[0] == "rotate":
            _, supplier, gen = row
            assert type(supplier) is type(gen) is int and 1 <= supplier <= 4
            assert current[supplier] < gen <= terminal["generation"][supplier]
            current[supplier] = gen
            continue
        op, t, permit, n = row
        assert type(n) is int and n in (1, 2)
        assert type(t) is type(permit) is list and len(t) == 10 and len(permit) == 4
        assert all(type(i) is int for i in t + permit) and t[0] in jobs
        k = (t[0], n)
        job = jobs[t[0]]
        assert t == job["terms"] and permit == job["permits"][n - 1]
        issued, gen, _, supplier = permit
        assert 0 < issued <= terminal["rev"]
        assert supplier == (1 if n == 1 else job["supplier"])
        assert gen <= terminal["generation"][supplier]
        if n == 2:
            assert "fence" in seen.get((t[0], 1), ())
            assert job["permits"][0][0] < issued
        old = seen.get(k, set())
        new = reference(old, op, gen < current[supplier])
        assert new is not None and new != old, "missing prerequisite or duplicate event"
        if op == "admit":
            current[supplier] = gen
        seen[k] = new

    signed = {}
    for fact, _signature in journal:
        net, charter, kind, rows, chains, span = fact
        assert (net, charter) == (terminal["deployment"], terminal["charter"])
        assert kind in ("finished-part", "drained-fence")
        assert 1 <= len(rows) == len(chains) <= 16
        assert [t[0] for t in rows] == sorted({t[0] for t in rows})
        lo, at, pending, n = span
        assert all(type(i) is int for i in span)
        assert pending == 0 and n in (1, 2) and 0 <= lo <= at <= terminal["tick"]
        for t, chain in zip(rows, chains):
            k = (t[0], n)
            job = jobs[t[0]]
            assert k in seen and k not in signed and t == job["terms"]
            assert all(type(i) is int for i in t)
            assert all(type(i) is int for permit in chain for i in permit)
            assert chain == job["permits"][:n] and chain[-1][2] == lo
            limit = t[5] + (3 if n == 1 else 5)
            if kind == "finished-part":
                assert "observe" in seen[k] and at < limit
            else:
                assert "fence" in seen[k] and at == limit
            signed[k] = kind

    for idx, j in jobs.items():
        for n, permit in enumerate(j["permits"], 1):
            if permit[0]:
                assert "admit" in seen.get((idx, n), ()), "missing admission history"
        backup = bool(j["permits"][1][0])
        if backup:
            assert signed.get((idx, 1)) == "drained-fence"
        if j["paid"]:
            assert signed.get((idx, 1 + backup)) == "finished-part"
            assert j["paid"] == j["permits"][int(backup)][3]
        if j["phase"] == "unfinished":
            assert signed.get((idx, 1 + backup)) == "drained-fence"
    return len(history)


def dual_fact(plant, custody, terms, signatures):
    """Settlement must match the same statement from both independent sources."""
    first, sig_a = plant
    second, sig_b = custody
    assert first == second and first[3] == terms and signatures[-2:] == [sig_a, sig_b]
    return first


def archive(folder):
    """Compare the reference with actual chain-4 outcomes after check.audit().

    This secondary structural check deliberately has no imports from the worker,
    reducer or deployment auditor. It cannot replace their signature checks.
    """

    def load(name):
        return json.loads((folder / (name + ".json")).read_bytes())

    proof = load("proof")
    ledger, replicas = proof[0], proof[1:]
    events, terminal = ledger["events"], ledger["terminal"]
    assert ledger["anchor"]["chain"] == 4
    assert [x["replica"] for x in replicas] == list(range(7))
    assert all(x["status"] == "PASS" and x["verified"] == len(events) for x in replicas)
    histories, receipts = {}, {}
    for role in ("plant", "custody"):
        history = load(role + "-queue")
        journal = load(role + "-journal")
        histories[role] = audit_queue(terminal, role, history, journal)
        receipts[role] = {
            (t[0], fact[-1][3]): (fact, sig) for fact, sig in journal for t in fact[3]
        }

    consumer = load("consumer")
    uses = {
        t[0]: (t, at)
        for (net, kind, t, at), _ in consumer
        if kind == "use" and net == terminal["deployment"]
    }
    assert len(consumer) == len(uses)
    # Only the execution projection is reproduced here. An admission roster,
    # escrow transfers and validator signatures belong to the deployment audit.
    active, paid, applied, pending = {}, {}, set(), set()
    closures = delayed = 0
    for event in events:
        cmd, signatures, _ = event["packet"]
        _, _, _, tick, op, terms, _, _ = cmd
        for index, t in enumerate(terms):
            key = t[0]
            if op in ("commission", "cut"):
                assert key not in active and key not in paid
                active[key] = 1
            elif op in ("unknown_B", "unknown_C"):
                assert active[key] == (1 if op == "unknown_B" else 2)
                pending.add(key)
            elif op in ("handoff", "rescue", "expire_cut", "finish_B", "finish_C"):
                n = 2 if op in ("expire_cut", "finish_C") else 1
                assert active.pop(key) == n and key not in paid
                pending.discard(key)
                fact = dual_fact(
                    receipts["plant"][key, n],
                    receipts["custody"][key, n],
                    terms,
                    signatures,
                )
                if op.startswith("finish"):
                    assert fact[2] == "finished-part"
                    paid[key] = fact[4][index][-1][3], tick
                    delayed += tick >= t[5] + (3 if n == 1 else 5)
                else:
                    assert fact[2] == "drained-fence"
                    closures += 1
                    if n == 1 and t[9] and tick < t[5] + 5:
                        active[key] = 2
            elif op == "apply":
                assert key not in applied and key in paid
                item, at = uses[key]
                assert t == item and paid[key][1] <= at <= tick
                applied.add(key)
        final = event["book"]["jobs"]
        assert {j["terms"][0]: j["paid"] for j in final if j["paid"]} == {
            k: v[0] for k, v in paid.items()
        }
        assert {j["terms"][0] for j in final if j["applied"]} == applied
        phases = {"primary": 1, "backup": 2, "unknown_B": 1, "unknown_C": 2}
        assert {
            j["terms"][0]: phases[j["phase"]] for j in final if j["phase"] in phases
        } == active
        assert {
            j["terms"][0] for j in final if j["phase"].startswith("unknown_")
        } == pending
    assert set(uses) == applied and events[-1]["book"] == terminal
    return dict(
        folder=folder.name,
        revisions=len(events),
        histories=histories,
        payments=len(paid),
        applications=len(applied),
        fences=closures,
        payments_after_deadline=delayed,
        open_attempts=len(active),
        quarantined=sorted(pending),
        escrow=terminal["escrow"],
        proof_sha256=hashlib.sha256((folder / "proof.json").read_bytes()).hexdigest(),
    )


# Test inputs are fixed and have no authority outside the local simulator.
NET = "13" * 32
T = [7, 0, 5, 0, 1, 0, 12, 6, 1, 9]
P = [3, 0, 0, 1]
S = [7, 0, 3, 3]
FULL = tuple(REQUIRES)


def refused(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(("expected refusal", args))


def send(q, action, n=1):
    if action == "rotate":
        return q.rotate(1 if n == 1 else 3, 1)
    return q.event(action, T, P if n == 1 else S, n)


def expect(response, facts, duplicate):
    assert response["phase"] == next(
        (v for k, v in LABELS.items() if k in facts), "missing"
    )
    assert response["duplicate"] is duplicate
    assert response["pending"] == int(
        "admit" in facts and not {"start", "fence"} & facts
    )
    assert response["effects"] == int("effect" in facts)
    for key, fact in (
        ("started", "start"),
        ("complete", "complete"),
        ("observed", "observe"),
        ("ack", "ack"),
        ("fenced", "fence"),
    ):
        assert response[key] is (fact in facts)


def exhaustive(role):
    """One representative per reachable pair of fact sets and rotation bits."""
    from plant import Queue

    initial = (frozenset(), frozenset(), frozenset())
    paths = deque([(initial, ())])
    visited = {initial}
    edges = declined = repeated = depth = 0
    with closing(sqlite3.connect(":memory:")) as db:
        q = Queue(db, role, NET)
        q.provision()
        while paths:
            state, trace = paths.popleft()
            depth = max(depth, len(trace))
            db.execute("BEGIN IMMEDIATE")
            for instruction in trace:
                send(q, *instruction)
            prior = q.history()
            assert len(prior) == len(trace)
            for n in (1, 2):
                for action in (*FULL, "fence", "status", "rotate"):
                    edges += 1
                    db.execute("SAVEPOINT probe")
                    first, second, retired = state
                    old = state[n - 1]
                    new = reference(old, action, n in retired)
                    expected = None
                    if action == "rotate":
                        expected = first, second, retired | {n}
                    elif new is not None and (n == 1 or "fence" in first):
                        expected = (
                            (new, second, retired) if n == 1 else (first, new, retired)
                        )
                    if expected is None:
                        refused(send, q, action, n)
                        declined += 1
                    else:
                        observed = send(q, action, n)
                        duplicate = state == expected and action != "status"
                        repeated += duplicate
                        if action == "rotate":
                            assert observed == 1
                        else:
                            expect(observed, new, duplicate)
                        assert sum("effect" in f for f in expected[:2]) <= 1
                        if expected not in visited:
                            paths.append((expected, trace + ((action, n),)))
                            visited.add(expected)
                    after = q.history()
                    changed = expected is not None and expected != state
                    assert (
                        after[: len(prior)] == prior
                        and len(after) == len(prior) + changed
                    )
                    if changed:
                        permit = P if n == 1 else S
                        assert after[-1] == (
                            ["rotate", permit[3], 1]
                            if action == "rotate"
                            else [action, T, permit, n]
                        )
                    db.execute("ROLLBACK TO probe")
                    db.execute("RELEASE probe")
            db.rollback()
    return dict(
        states=len(visited),
        transitions=edges,
        refusals=declined,
        idempotent=repeated,
        max_shortest_path=depth,
    )


def crash_child(path, checkpoint):
    from plant import Queue

    db = sqlite3.connect(path)
    db.execute("PRAGMA synchronous=FULL")
    q = Queue(db, "plant", NET)
    if checkpoint == "uncommitted":
        db.execute("BEGIN IMMEDIATE")
        send(q, "admit")
    else:
        send(q, checkpoint)
    os.kill(os.getpid(), signal.SIGKILL)


def recovery(folder):
    from plant import Queue

    path = folder / "plant.sqlite"
    phases = []
    with closing(sqlite3.connect(path)) as db:
        Queue(db, "plant", NET).provision()
    for step in ("uncommitted", *FULL):
        child = subprocess.run(
            [sys.executable, "-B", __file__, "crash", path, step],
            timeout=15,
            check=False,
        )
        assert child.returncode == -signal.SIGKILL
        with closing(sqlite3.connect(path)) as db:
            q = Queue(db, "plant", NET)
            state = send(q, "status")
            phases.append(state["phase"])
            refused(send, q, "admit", 2)
            if step == "uncommitted":
                assert not q.history() and state["phase"] == "missing"
                refused(send, q, "fence")
                continue
            expected = list(FULL[: FULL.index(step) + 1])
            assert send(q, step)["duplicate"]
            assert [row[0] for row in q.history()] == expected
            expect(state, set(expected), False)
            if state["started"]:
                refused(send, q, "fence")
    return phases


def races(folder):
    """Independent connections compete on the same durable resource."""
    from plant import Queue

    path = folder / "races.sqlite"
    winners = {}
    with closing(sqlite3.connect(path)) as db, ThreadPoolExecutor(6) as pool:
        q = Queue(db, "plant", NET)
        q.provision()

        def race(t, choices):
            ready = threading.Barrier(len(choices), timeout=15)

            def submit(command):
                with closing(sqlite3.connect(path, timeout=10)) as other:
                    contender = Queue(other, "plant", NET)
                    op, permit, n = command
                    ready.wait()
                    try:
                        result = contender.event(op, t, permit, n)
                    except ValueError as exc:
                        if exc.__cause__:
                            raise
                        return "refused"
                    return "duplicate" if result["duplicate"] else result["phase"]

            return list(pool.map(submit, choices))

        for idx in range(8):
            t = [idx, *T[1:]]
            for action in ("admit", "deliver"):
                q.event(action, t, P, 1)
            results = race(t, [("start", P, 1), ("fence", P, 1)])
            winner = q.event("status", t, P, 1)["phase"]
            assert winner in ("started", "fenced") and sorted(results) == sorted(
                ["refused", winner]
            )
            winners[winner] = winners.get(winner, 0) + 1

        send_job = [9, *T[1:]]
        for action in ("admit", "fence"):
            q.event(action, send_job, P, 1)
        choices = [("admit", [7, 0, 3, i], 2) for i in (2, 3, 4)] * 2
        results = race(send_job, choices)
        assert results.count("admitted") == results.count("duplicate") == 1
        assert results.count("refused") == 4
        [permit] = [p for _, t, p, n in q.history() if t == send_job and n == 2]
        for action in ("deliver", "start"):
            q.event(action, send_job, permit, 2)
        results = race(send_job, [("effect", permit, 2)] * 6)
        assert results.count("effected") == 1 and results.count("duplicate") == 5
        assert sum(row[0] == "effect" for row in q.history()) == 1
        refused(q.event, "deliver", send_job, P, 1)
    return dict(
        start_fence=winners,
        replacement_contenders=6,
        admitted=1,
        simultaneous_effects=6,
        committed_effects=1,
    )


def durability():
    from plant import Queue

    # Rollback of a worker's own update must also roll back the queue. A caller
    # catching a queue refusal retains its earlier uncommitted operations.
    with closing(sqlite3.connect(":memory:")) as db:
        q = Queue(db, "plant", NET)
        refused(send, q, "admit")
        q.provision()
        refused(q.provision)
        db.execute("CREATE TABLE journal(k TEXT PRIMARY KEY)")
        db.execute("INSERT INTO journal VALUES('cut')")
        send(q, "admit")
        refused(send, q, "effect")
        assert send(q, "status")["phase"] == "admitted"
        db.rollback()
        assert not q.history() and not list(db.execute("SELECT * FROM journal"))
        with db:
            db.execute("INSERT INTO journal VALUES('cut')")
            for op in FULL:
                send(q, op)
        assert not db.in_transaction
        for role, net in (("custody", NET), ("plant", NET + "00")):
            refused(Queue(db, role, net).history)
        for mutation in (
            "DROP TABLE queue_log",
            "DELETE FROM queue_root",
            "DELETE FROM queue_log",
            "DELETE FROM queue_log WHERE seq=3",
            "DELETE FROM queue_log WHERE seq=7",
            "UPDATE queue_root SET n=1",
            "UPDATE queue_root SET head=X'AB'",
            "UPDATE queue_log SET event='[]' WHERE seq=4",
            "UPDATE queue_log SET event=replace(event,'deliver','fence')",
        ):
            db.execute("BEGIN IMMEDIATE")
            db.execute(mutation)
            broken = Queue(db, "plant", NET)
            refused(broken.history)
            for op in ("admit", "fence", "effect"):
                refused(send, broken, op)
            db.rollback()
        assert send(q, "status")["ack"]

    # The same application order identifier is available on a new deployment.
    with closing(sqlite3.connect(":memory:")) as db:
        q = Queue(db, "plant", NET + "00")
        q.provision()
        refused(q.event, "admit", T, [3, 0, 2, 1], 1)
        refused(q.event, "admit", T, [3, 0, 0, 2], 1)
        send(q, "admit")
        for arg, count in ((T, 10), (P, 4)):
            for pos in range(count):
                for bad in (True, -1, 1.0, "0", 65536, arg[pos] + 1):
                    value = [*arg[:pos], bad, *arg[pos + 1 :]]
                    t, p = (value, P) if arg == T else (T, value)
                    refused(q.event, "deliver", t, p, 1)
        for bad in (0, True, 1.0, 3, None):
            refused(q.event, "deliver", T, P, bad)
        refused(q.event, "vote", T, P, 1)
        refused(q.event, "deliver", T, P[:-1], 1)
        refused(q.event, "deliver", T[:-1], P, 1)
        send(q, "fence")
        refused(q.event, "admit", T, [3, 0, 3, 3], 2)
        refused(q.event, "admit", T, [7, 0, 3, 1], 2)
        refused(q.event, "admit", T, [7, 0, 2, 3], 2)
        refused(q.event, "admit", T, [7, 0, 5, 3], 2)
        refused(q.event, "admit", [*T[:-1], 5], S, 2)
        send(q, "admit", 2)
        send(q, "rotate", 2)
        refused(send, q, "start", 2)
        refused(q.rotate, 3, 0)
        refused(q.rotate, True, 1)
        assert send(q, "fence", 2)["fenced"]


def projection_tests():
    """Unsigned fixtures exercise only the independent queue-to-receipt join."""
    from plant import Queue

    def statement(terms, negative=False):
        kind = "drained-fence" if negative else "finished-part"
        return [
            [
                NET,
                "charter",
                kind,
                terms,
                [[P] for _ in terms],
                [0, 3 if negative else 1, 0, 1],
            ],
            None,
        ]

    other = [8, 0, 6, 0, 2, 0, 12, 6, 1, 9]
    terms = [T, other]
    book = dict(
        jobs=[
            dict(terms=t, phase="accepted", paid=1, permits=[P, [0] * 4]) for t in terms
        ],
        rev=8,
        tick=6,
        generation=[0] * 5,
        deployment=NET,
        charter="charter",
    )
    histories = {}
    for role in ("plant", "custody"):
        with closing(sqlite3.connect(":memory:")) as db:
            q = Queue(db, role, NET)
            q.provision()
            order = terms if role == "plant" else terms[::-1]
            for t in order:
                for op in FULL[:-1]:
                    q.event(op, t, P, 1)
            histories[role] = q.history()
    assert histories["plant"] != histories["custody"]
    invalid = 0
    for role, h in histories.items():
        both = statement(terms)
        assert audit_queue(book, role, h, [both]) == 12
        assert audit_queue(book, role, h, [statement([other]), statement([T])]) == 12
        for history, journal in (
            (h, [both, statement([T])]),
            (h, [statement([T]), statement(terms, True)]),
            (h, [statement(terms, True)]),
            (h, []),
            (h[:-1], [both]),
            (h + [h[-1]], [both]),
            (list(reversed(h)), [both]),
            ([["rotate", 1, 1]] + h, [both]),
            ([["admit", T, [4, 0, 0, 1], 1]] + h[1:], [both]),
        ):
            try:
                audit_queue(book, role, history, journal)
            except AssertionError:
                invalid += 1
            else:
                raise AssertionError(
                    ("invalid queue or evidence", role, history, journal)
                )
    # Either witness can independently sign a local event while the other
    # observes the opposite. Neither combination authorizes settlement.
    for j in book["jobs"]:
        j.update(phase="unknown_B", paid=0)
    for absent in ("plant", "custody"):
        verdicts = {}
        for role, h in histories.items():
            if role == absent:
                with closing(sqlite3.connect(":memory:")) as db:
                    q = Queue(db, role, NET)
                    q.provision()
                    for t in terms:
                        for action in ("admit", "fence"):
                            q.event(action, t, P, 1)
                    h = q.history()
            verdicts[role] = statement(terms, role == absent)
            audit_queue(book, role, h, [verdicts[role]])
        try:
            dual_fact(verdicts["plant"], verdicts["custody"], terms, [None, None])
        except AssertionError:
            invalid += 1
        else:
            raise AssertionError("opposite observations accepted")
    return invalid


def main():
    with tempfile.TemporaryDirectory(prefix="plant-", dir=os.environ.get("R")) as tmp:
        folder = Path(tmp)
        model = {role: exhaustive(role) for role in ("plant", "custody")}
        assert model["plant"] == model["custody"]
        phases = recovery(folder)
        race = races(folder)
        durability()
        mutations = projection_tests()
    source = {
        f: hashlib.sha256(Path(__file__).with_name(f).read_bytes()).hexdigest()
        for f in ("plant.py", "plant_test.py")
    }
    print(
        json.dumps(
            dict(
                status="PASS",
                scope="local SQLite simulator, no native transactions",
                python=sys.version.split()[0],
                sqlite=sqlite3.sqlite_version,
                source_sha256=source,
                reference=model,
                after_sigkill=phases,
                races=race,
                queue_integrity="PASS",
                invalid_projections_rejected=mutations,
            ),
            sort_keys=True,
            indent=2,
        )
    )


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "crash":
        crash_child(*sys.argv[2:])
    elif len(sys.argv) > 2 and sys.argv[1] == "--archive":
        folders = [Path(arg).resolve() for arg in sys.argv[2:]]
        assert len(set(folders)) == len(folders)
        print(
            json.dumps(
                dict(
                    status="PASS",
                    scope="execution projection of local chain-4 proofs",
                    reference_sha256=hashlib.sha256(
                        Path(__file__).read_bytes()
                    ).hexdigest(),
                    deployments=[archive(d) for d in folders],
                ),
                sort_keys=True,
                indent=2,
            )
        )
    elif len(sys.argv) == 1:
        main()
    else:
        raise SystemExit("usage: python3 -B plant_test.py [--archive FOLDER...]")
