"""Local durable claims desk. The driver can stop the process, never edit its books."""

import json, os, sqlite3, subprocess, sys, time, hashlib
from dataclasses import asdict
from pathlib import Path
from model22 import Book

folder = Path(os.environ["R"]) / "service"
plan = [
    (0, "book"),
    (20, "deliver"),
    (60, "mature"),
    (90, "primary"),
    (100, "next"),
    (1800, "book"),
    (1820, "mature"),
    (1860, "backup"),
    (1870, "next"),
    (2000, "book"),
    (2010, "deliver"),
    (3390, "mature"),
    (3450, "backup"),
    (3500, "next"),
    (3510, "book"),
]


def worker(start, end):
    db = sqlite3.connect(folder / "journal.db")
    db.execute("pragma synchronous=FULL")
    db.execute(
        "create table if not exists events(id integer primary key, at real, action text, accepted integer, data text)"
    )
    db.execute("create table if not exists probes(at real, pid integer, state text)")
    while True:
        t = time.monotonic() - start
        with db:
            last = db.execute(
                "select id,data from events order by id desc limit 1"
            ).fetchone()
            i, s = (last[0] + 1, Book(**json.loads(last[1]))) if last else (0, Book())
            while i < len(plan) and plan[i][0] <= t:
                op = plan[i][1]
                n = s.apply(op)
                if n:
                    s = n
                s.verify()
                db.execute(
                    "insert into events values(?,?,?,?,?)",
                    (i, t, op, int(bool(n)), json.dumps(asdict(s))),
                )
                i += 1
            db.execute("insert into probes values(?,?,?)", (t, os.getpid(), s.state))
        if t >= end or (folder / "STOP").exists():
            break
        time.sleep(min(5, end - t))
    db.close()


def inspect():
    with sqlite3.connect(
        (folder / "journal.db").as_uri() + "?mode=ro&immutable=1", uri=True
    ) as db:
        probes = list(db.execute("select * from probes order by rowid"))
        rows = list(db.execute("select * from events order by id"))
    s = Book()
    for (i, t, op, ok, data), (due, action) in zip(rows, plan, strict=True):
        n = s.apply(action)
        s = n or s
        if not (
            t >= due
            and op == action
            and bool(ok) == bool(n)
            and asdict(s) == json.loads(data)
        ):
            raise ValueError(i)
    if rows[-1][3] or s.used != 780000 or s.calls + s.lock or probes[-1][0] < 3600:
        raise ValueError(rows[-1])
    print(
        json.dumps(
            dict(
                probes=len(probes),
                duration=probes[-1][0],
                pids=sorted({x[1] for x in probes}),
                longest_gap=max(b[0] - a[0] for a, b in zip(probes, probes[1:])),
                ending=asdict(s),
            )
        )
    )


def launch():
    folder.mkdir()
    start = time.monotonic()
    with (folder / "plan.json").open("x") as f:
        json.dump(
            dict(
                utc=time.time(),
                start=start,
                plan=plan,
                ends=[40, 2400, 3600],
                code={
                    n: hashlib.sha256(
                        Path(__file__).with_name(n).read_bytes()
                    ).hexdigest()
                    for n in ("service.py", "model22.py")
                },
            ),
            f,
        )
    for end in (40, 2400, 3600):
        subprocess.run(
            [sys.executable, "-B", __file__, str(start), str(end)],
            check=True,
            timeout=end + 45 - (time.monotonic() - start),
        )
        if (folder / "STOP").exists():
            raise SystemExit("operator stopped")
    inspect()


if __name__ == "__main__":
    if len(sys.argv) == 3:
        worker(*map(float, sys.argv[1:]))
    elif len(sys.argv) == 2:
        inspect()
    else:
        launch()
