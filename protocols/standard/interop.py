"""Two fresh implementations over message-authenticated loopback. No broker key."""

from pathlib import Path
import os, subprocess as sp, socket, sys, secrets, json, time
from profile import *

HERE = Path(__file__).resolve().parent


def send(sock, data):
    require("\n" not in data and len(data) <= 4096, "frame")
    sock.sendall(data.encode("ascii") + b"\n")


def read(stream):
    line = stream.readline(4098)
    require(line.endswith(b"\n") and len(line) <= 4097, "frame length or closed peer")
    return line[:-1].decode("ascii")


def peer(root, language):
    root.mkdir()
    exe = (
        [sys.executable, "-B", HERE / "peer.py"]
        if language == "python"
        else [os.environ["NODE"], HERE / "peer.mjs"]
    )
    with socket.create_server(("127.0.0.1", 0)) as listener:
        listener.settimeout(25)
        local = socket.create_connection(listener.getsockname(), timeout=25)
        remote, _ = listener.accept()
        # Only this preconnected stream enters the role, never a port accepting callers.
        require(remote.getpeername() == local.getsockname())
    with remote:
        env = {
            "HOME": str(root),
            "TMPDIR": str(root),
            "PATH": "/usr/bin:/bin",
            "PYTHONNOUSERSITE": "1",
        }
        proc = sp.Popen(exe, cwd=root, stdin=remote, stdout=remote, env=env)
    return proc, local, local.makefile("rb")


def downstream(base, artifact, challenge):
    if base[6] == "rail/1":
        a, b = map(int, base[7].split("."))
        stock = [1] * (a + 2) + [0] + [2] * (b + 4) + [0] * (93 - a - b)
        right = stock[a + 3 : a + 3 + b]
        rail = bytes(stock[:a] + right)
        require(len(stock) == 100 and rail.hex() == artifact, "assembly")
        return dict(
            stock=100,
            length=len(rail),
            scrap=6,
            kerf=2,
            unused=92 - len(rail),
            mounted=digest(challenge + rail.hex()),
            value=len(rail),
        )
    tasks = jobs(base[7])
    events = []
    finished = {}
    clock = 0
    earned = 0
    for label in artifact:
        k = int(label)
        duration, due, benefit, after = tasks[k - 1]
        require(k not in finished and (after == 0 or after in finished), "consumer")
        clock += duration
        finished[k] = clock
        events.append([k, clock, max(clock - due, 0)])
        if clock <= due:
            earned += benefit
    require(len(finished) == 5)
    return dict(
        events=events, value=earned, completion=digest(challenge + json.dumps(events))
    )


def exchange(
    d, service, spec, reverse=False, decline=False, mutate=None, outside=300000
):
    d.mkdir()
    langs = ["node", "python"] if reverse else ["python", "node"]
    start = time.perf_counter_ns()
    peers = []
    try:
        for n, language in enumerate(langs):
            peers.append(peer(d / str(n), language))
        ids = [read(p[2]) for p in peers]
        now = int(time.time())
        base = [
            TAG,
            BIND,
            secrets.token_hex(32),
            *ids,
            secrets.token_hex(32),
            service,
            spec,
            str(now + 60),
        ]
        c = dict(base=base, now=now, until=now + 90, limit=1000000)
        (d / "introduction.json").write_text(json.dumps(c))
        for i, role in enumerate(("buyer", "seller")):
            extra = (
                {"outside": 100 if decline else outside} if not i else {"cost": 180000}
            )
            send(peers[i][1], json.dumps(dict(c, role=role, **extra)))
        lines = []
        for i in range(5):
            line = read(peers[i % 2][2])
            verify(line, c, i, lines[-1] if i else "")
            lines.append(line)
            send(peers[1 - i % 2][1], mutate(line) if mutate and i == 1 else line)
            if (decline or mutate or outside < 198000) and i == 1:
                require(peers[0][0].wait(25) == 3, "expected refusal")
                require(len((d / "0/journal").read_text().splitlines()) <= 2)
                return {"outcome": "refused", "debit": 0, "buyer": langs[0]}
        require(all(p[0].wait(25) == 0 for p in peers))
        for i in range(2):
            observed = (d / str(i) / "journal").read_text().splitlines()
            require(
                journal(observed, c) == 5 and observed == lines, "journal divergence"
            )
        challenge = digest(lines[0])
        result = downstream(base, parse(lines[3])[12], challenge)
        require(result["value"] == consume(service, spec, parse(lines[3])[12]))
        out = dict(
            service=service,
            roles=langs,
            commitment=digest(lines[-1]),
            outcome="accepted",
            price=int(parse(lines[1])[10]),
            result=result,
            elapsedUs=(time.perf_counter_ns() - start) // 1000,
        )
        (d / "verified.json").write_text(json.dumps(out))
        return out
    finally:
        for p, s, f in peers:
            f.close()
            s.close()
            if p.poll() is None:
                p.kill()
            p.wait(5)


def controls(d):
    d.mkdir()
    rows = []
    for reverse in (False, True):
        for kind, spec in [
            ("rail/1", "35.55"),
            ("schedule/1", "7.9.1.0-1.1.40.0-2.4.5.2-1.4.8.2-3.8.9.3"),
        ]:
            rows.append(exchange(d / str(len(rows)), kind, spec, reverse))
        rows.append(exchange(d / str(len(rows)), "rail/1", "24.43", reverse, True))
        rows.append(
            exchange(
                d / str(len(rows)),
                "rail/1",
                "24.43",
                reverse,
                mutate=lambda s: s.replace("198000", "198001"),
            )
        )
    return rows


if __name__ == "__main__":
    print(json.dumps(controls(Path(sys.argv[1]))))
