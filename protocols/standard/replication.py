"""Three private crash-only voters. Safety by prefix intersection, no equivocation recovery."""

import os, sys, subprocess, json, sqlite3, selectors
from pathlib import Path
from profile import journal, require, parse, digest


def replica(folder):
    db = sqlite3.connect(folder / "votes.db")
    db.execute("pragma synchronous=full")
    db.execute(
        "create table if not exists votes (slot integer primary key, msg text not null)"
    )
    cfg = json.loads((folder / "anchor").read_text())

    def read():
        rows = [x[0] for x in db.execute("select msg from votes order by slot")]
        journal(rows, cfg)
        return rows

    for line in sys.stdin:
        try:
            require(len(line) <= 8192)
            data = json.loads(line)
            rows = read()
            if data != []:
                index, frame = data
                require(type(index) == int and 0 <= index <= len(rows) < 6)
                if index == len(rows):
                    journal(rows + [frame], cfg)
                    with db:
                        db.execute("insert into votes values (?,?)", (index, frame))
                else:
                    require(rows[index] == frame)
            print(json.dumps(read()), flush=True)
        except (ValueError, TypeError, IndexError, KeyError):
            print("null", flush=True)


def ask(p, item):
    p.stdin.write(json.dumps(item) + "\n")
    p.stdin.flush()
    with selectors.DefaultSelector() as sel:
        sel.register(p.stdout, selectors.EVENT_READ)
        require(sel.select(25), "missing voter")
    return json.loads(p.stdout.readline())


def cold(d):
    voters = {}
    try:
        for i in range(3):
            voters[i] = subprocess.Popen(
                [sys.executable, "-B", __file__, "voter", str(d / str(i))],
                text=True,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
            )
        # New leader sees no previous memory. It must find durable agreement.
        responses = [ask(v, []) for v in voters.values()]
        prefix = []
        for i in range(5):
            options = [r[i] for r in responses if r[:i] == prefix and len(r) > i]
            same = [
                candidate for candidate in set(options) if options.count(candidate) >= 2
            ]
            if not same:
                break
            prefix.extend(same)
        for v in voters.values():
            for i, msg in enumerate(prefix):
                require(ask(v, [i, msg]) is not None)
        print(json.dumps(prefix), flush=True)
    finally:
        for v in voters.values():
            v.stdin.close()
            v.wait(10)


def drill(d, ref):
    d.mkdir()
    cfg = (ref / "introduction.json").read_bytes()
    rows = (ref / "0/journal").read_text().splitlines()
    journal(rows, json.loads(cfg))
    ps = []
    try:
        for i in range(3):
            path = d / str(i)
            path.mkdir()
            (path / "anchor").write_bytes(cfg)
            ps.append(
                subprocess.Popen(
                    [sys.executable, "-B", __file__, "voter", str(path)],
                    text=True,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                )
            )
        for j in range(2):
            for p in ps:
                require(ask(p, [j, rows[j]]) == rows[: j + 1])
        for p in ps[:2]:
            require(ask(p, [2, rows[2]]) == rows[:3])
        for p in ps:
            p.kill()
            p.wait(5)
        ps.clear()
        recovered = json.loads(
            subprocess.check_output(
                [sys.executable, "-B", __file__, "recover", str(d)], timeout=80
            )
        )
        require(recovered == rows[:3])
        for i in (1, 2):
            p = subprocess.Popen(
                [sys.executable, "-B", __file__, "voter", str(d / str(i))],
                text=True,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
            )
            ps.append(p)
            require(ask(p, []) == recovered)
            require(ask(p, [2, rows[2]]) == recovered and ask(p, [2, rows[1]]) is None)
            for j in (3, 4):
                require(ask(p, [j, rows[j]]) == rows[: j + 1])
        for p in ps:
            p.stdin.close()
            p.wait(10)
        ps.clear()
        final = json.loads(
            subprocess.check_output(
                [sys.executable, "-B", __file__, "recover", str(d)], timeout=80
            )
        )
        require(final == rows)
        return dict(
            agreed=len(recovered),
            caughtUp=len(final),
            asset="bilateral claim",
            price=int(parse(final[2])[10]),
            head=digest(final[4]),
        )
    finally:
        for p in ps:
            if p.poll() is None:
                p.kill()
            p.wait(10)


if __name__ == "__main__":
    if sys.argv[1] == "voter":
        replica(Path(sys.argv[2]))
    elif sys.argv[1] == "recover":
        cold(Path(sys.argv[2]))
    else:
        print(json.dumps(drill(Path(sys.argv[1]), Path(sys.argv[2]))))
