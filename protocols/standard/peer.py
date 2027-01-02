"""Private process. It only signs the next message in one authorized exchange."""

from pathlib import Path
import os, sys, json
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from profile import *


def append(line):
    with Path("journal").open("a") as f:
        f.write(line + "\n")
        f.flush()
        os.fsync(f.fileno())


def bounded():
    line = sys.stdin.buffer.readline(4098)
    require(len(line) <= 4097 and line.endswith(b"\n"), "frame")
    return line[:-1].decode("ascii")


def main():
    require(not Path("journal").exists(), "use a fresh opportunity directory")
    sk = Ed25519PrivateKey.generate()
    own = sk.public_key().public_bytes_raw().hex()
    print(own, flush=True)
    c = json.loads(bounded())
    if "discover" in c:
        prefix = c["discover"]
        require(
            len(prefix) == 6
            and prefix[:2] == [TAG, "discover/1"]
            and prefix[5] in SERVICES
        )
        require(all(re.fullmatch("[0-9a-f]{64}", i) for i in prefix[2:5]))
        cost = c["cost"]
        body = prefix + [
            own,
            str(cost + (cost + 9) // 10),
            str(c["until"]),
            "claim-only",
        ]
        print(pack(body + [sk.sign(pack(body).encode()).hex()]), flush=True)
        c = json.loads(bounded())
        b = c["base"]
        require(
            c["role"] == "seller"
            and c["cost"] == cost
            and b[2:7] == prefix[2:4] + [own] + prefix[4:6]
            and b[8] == body[8]
        )
    for field in (
        "now",
        "until",
        "limit",
        "outside" if c["role"] == "buyer" else "cost",
    ):
        require(
            type(c[field]) is int
            and 0 <= c[field] <= (2**53 - 1 if field in ("now", "until") else 1000000)
        )
    require(c["base"][3 if c["role"] == "buyer" else 4] == own)
    require(c["role"] in ROLES and c["base"][6] in SERVICES)
    answer = produce(*c["base"][6:8])
    prev = ""
    for n, role in enumerate(ROLES):
        if c["role"] == role:
            amount = (
                "0"
                if not n
                else (
                    str(c["cost"] + (c["cost"] + 9) // 10)
                    if n == 1
                    else parse(prev)[10]
                )
            )
            if n == 2:
                require(number(amount) <= min(c["limit"], c["outside"]), "declined")
            out = answer if n == 3 else digest(parse(prev)[12]) if n == 4 else ""
            data = c["base"] + [OPS[n], amount, digest(prev) if n else ZERO, out]
            line = pack(data + [sk.sign(pack(data).encode()).hex()])
        else:
            line = bounded()
        verify(line, c, n, prev)
        append(line)
        if c["role"] == role:
            print(line, flush=True)
        prev = line


if __name__ == "__main__":
    try:
        main()
    except (EOFError, ValueError, IndexError, TypeError, KeyError):
        sys.exit(3)
