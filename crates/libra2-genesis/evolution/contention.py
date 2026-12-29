"""Exercise both serializations of local and external use against the real signer.
All inputs are disposable. No command ever has a complete set of signatures.
"""

import os, sys, sqlite3, time, subprocess as sp, tempfile, json
from pathlib import Path
from nacl.signing import SigningKey
from account import digest, initial, verify
from review import record
import goods


def check(folder, external_first):
    secret = SigningKey.generate()

    def fresh():
        return list(bytes(SigningKey.generate().verify_key))

    charter = dict(
        founders=[dict(roles=[fresh() for i in range(3)]) for j in range(3)],
        gate=fresh(),
        issuer=fresh(),
        nonce=fresh(),
    )
    charter["founders"][0]["roles"][0] = list(bytes(secret.verify_key))
    cfg = dict(
        charter=charter,
        anchor=dict(
            chain=0, mechanism="direct", charter=list(digest("charter", charter))
        ),
    )
    pin = digest("deployment", cfg["anchor"]).hex()
    (folder / "deployment.json").write_text(json.dumps(cfg))
    (folder / "pin.json").write_text(json.dumps(pin))
    (folder / "keys").write_bytes(bytes(secret) + os.urandom(64))
    b = initial(cfg)
    b.update(
        phase="OPEN",
        rev=5,
        escrow=0,
        cash=[110, 110, 30, 20, 10, 10, 10, 0],
        deployment=pin,
    )
    b["keys"].extend(bytes(fresh()).hex() for i in range(6))
    con = sqlite3.connect(folder / "owner.sqlite")
    with con:
        con.execute("create table journal(k text primary key,v text)")
        con.execute("insert into journal values('book',?)", (json.dumps(b),))
    row = [0, 0, 7, 10, 0, 6, 0]
    rows = [row + [9, 1, 0]]
    cmd = [
        pin,
        time.time_ns() // 1000 + 90000000,
        b["generation"],
        5,
        "bind",
        rows,
        digest("artifact", goods.plan([row])).hex(),
        b["charter"],
    ]
    requests = [["local", row], ["consent", cmd]]
    if external_first:
        requests.reverse()

    def client():
        return sp.Popen(
            [sys.executable, "-B", Path(__file__).with_name("principal.py"), "owner0"],
            cwd=folder,
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            stderr=sp.PIPE,
        )

    def encode(batch):
        return b"".join(json.dumps(x).encode() + b"\n" for x in batch)

    with client() as p:
        p.stdin.write(encode([["request", rows, 14, False]]))
        p.stdin.flush()
        assert json.loads(p.stdout.readline())[0]
        with client() as twin:
            _, err = twin.communicate(b"", timeout=8)
            assert twin.returncode != 0 and b"BlockingIOError" in err
        # Both writers are pending before either gets a response. The
        # single-owner queue is the serialization point under test.
        p.stdin.write(encode(requests))
        p.stdin.flush()
        first, second = [json.loads(p.stdout.readline()) for _ in requests]
        assert first[0] and not second[0]
        if external_first:
            verify(b["keys"][0], "intent", cmd, first[1])
        else:
            verify(
                b["keys"][0],
                "local",
                [pin, row, first[1]["use"]],
                first[1]["signature"],
            )
        p.kill()
        p.wait(timeout=5)
    with client() as p:
        out, err = p.communicate(encode(requests[::-1]), timeout=10)
        denied, same = map(json.loads, out.splitlines())
        assert not denied[0] and same == first and p.returncode == 0
    keys = {k for k, in con.execute("select k from journal")}
    con.close()
    assert ("used/0" in keys) != external_first and (
        "promise/5" in keys
    ) == external_first
    return dict(
        first=requests[0][0],
        excluded=requests[1][0],
        crash_replay=True,
        duplicate_worker_denied=True,
    )


if __name__ == "__main__":
    results = []
    for order in (True, False):
        with tempfile.TemporaryDirectory(dir=Path(os.environ["V"]) / "private") as tmp:
            results.append(check(Path(tmp), order))
    record("contention", results)
    print("Owner route exclusion", results)
