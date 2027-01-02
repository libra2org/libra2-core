"""Experimental ALink bilateral/23 grammar, finite serial transaction and two service validators."""

from hashlib import sha256
import itertools, json, re
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

TAG = "ALink/23-candidate"
BIND = "bilateral/1"
ROLES = ("buyer", "seller", "buyer", "seller", "buyer")
OPS = ("need", "quote", "reserve", "deliver", "accept")
SERVICES = ("rail/1", "schedule/1")
ZERO = "0" * 64


def require(test, reason="invalid"):
    if not test:
        raise ValueError(reason)


def number(x):
    require(
        type(x) == str and re.fullmatch("0|[1-9][0-9]{0,19}", x) and int(x) < 2**64,
        "integer",
    )
    return int(x)


def digest(data):
    return sha256(data.encode("ascii")).hexdigest()


def pack(arr):
    require(
        type(arr) == list
        and all(
            type(s) == str and re.fullmatch(r"[A-Za-z0-9./-]{0,512}", s) for s in arr
        ),
        "alphabet",
    )
    return json.dumps(arr, separators=(",", ":"), ensure_ascii=True)


def parse(raw):
    require(type(raw) == str and len(raw) <= 4096 and raw.isascii(), "framing")
    row = json.loads(raw)
    require(pack(row) == raw and len(row) == 14, "canonical")
    return row


def jobs(spec):
    rows = [tuple(map(number, x.split("."))) for x in spec.split("-")]
    require(
        len(rows) == 5
        and all(
            len(r) == 4
            and 1 <= r[0] <= 9
            and 1 <= r[1] <= 45
            and 1 <= r[2] <= 99
            and 0 <= r[3] <= i
            for i, r in enumerate(rows)
        ),
        "jobs",
    )
    return rows


def score(rows, plan):
    require(sorted(plan) == list("12345"), "order")
    done = set()
    clock = total = 0
    for label in plan:
        duration, due, weight, parent = rows[int(label) - 1]
        require(not parent or parent in done, "precedence")
        done.add(int(label))
        clock += duration
        if clock <= due:
            total += weight
    return total


def produce(service, spec):
    if service == "rail/1":
        a, b = map(number, spec.split("."))
        require(min(a, b) >= 10 and a + b <= 92, "stock")
        return "01" * a + "02" * b
    require(service == "schedule/1", "service")
    rows = jobs(spec)
    best = -1
    for perm in itertools.permutations("12345"):
        try:
            v = score(rows, perm)
        except ValueError:
            continue
        if v > best:
            best = v
            answer = "".join(perm)
    return answer


def consume(service, spec, out):
    if service == "rail/1":
        a, b = map(number, spec.split("."))
        raw = bytes.fromhex(out)
        require(
            10 <= min(a, b)
            and a + b <= 92
            and len(raw) == a + b
            and all(c == (1 if i < a else 2) for i, c in enumerate(raw)),
            "rail",
        )
        return len(raw)
    return score(jobs(spec), out)


def verify(raw, c, n, prev):
    row = parse(raw)
    (
        tag,
        profile,
        pin,
        buyer,
        seller,
        nonce,
        service,
        spec,
        expiry,
        op,
        amount,
        parent,
        out,
        sig,
    ) = row
    require(
        row[:9] == c["base"] and tag == TAG and profile == BIND and op == OPS[n],
        "binding",
    )
    require(
        all(re.fullmatch("[0-9a-f]{64}", x) and x != ZERO for x in row[2:6])
        and buyer != seller,
        "identity",
    )
    require(parent == (digest(prev) if n else ZERO), "predecessor")
    require(service in SERVICES and re.fullmatch("[0-9a-f]{128}", sig), "unsupported")
    require(c["now"] < number(expiry) <= c["until"], "expired")
    if n == 0:
        require(amount == "0")
    elif n == 1:
        require(0 < number(amount) <= 1000000)
    else:
        require(amount == parse(prev)[10])
    if n == 3:
        require(produce(service, spec) == out, "output")
    elif n == 4:
        require(out == digest(parse(prev)[12]))
    else:
        require(not out)
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(row[3 + n % 2])).verify(
            bytes.fromhex(sig), pack(row[:-1]).encode()
        )
    except InvalidSignature:
        raise ValueError("signature")
    return row


def journal(lines, c):
    prev = ""
    for n, line in enumerate(lines):
        require(n < 5, "terminal")
        row = verify(line, c, n, prev)
        prev = line
        if n == 2:
            require(number(row[10]) <= c["limit"], "cap")
    return len(lines)
