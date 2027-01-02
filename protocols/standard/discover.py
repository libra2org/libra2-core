"""Challenge two independently keyed peers before choosing one. No directory trust."""

from interop import peer, send, read, downstream
from profile import *
import time, secrets, sys
from pathlib import Path


def choose(cards, allowed, challenge, now, ceiling):
    quotes = {}
    for line in cards:
        require(len(line) <= 4096)
        a = json.loads(line)
        require(pack(a) == line and len(a) == 11)
        require(
            a[:6] == challenge
            and a[6] in allowed
            and now < number(a[8]) <= now + 90
            and a[9] == "claim-only"
        )
        require(0 < number(a[7]) <= 1000000 and re.fullmatch("[0-9a-f]{128}", a[10]))
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(a[6])).verify(
                bytes.fromhex(a[10]), pack(a[:10]).encode()
            )
        except InvalidSignature:
            raise ValueError("signature")
        require(quotes.setdefault(a[6], line) == line, "conflicting offers")
    return min(
        (
            (number(json.loads(x)[7]), k)
            for k, x in quotes.items()
            if number(json.loads(x)[7]) <= ceiling
        ),
        default=None,
    )


def exercise(d, flip=False):
    d.mkdir()
    agents = []
    try:
        names = ["node", "python", "node"] if flip else ["python", "node", "python"]
        for i, n in enumerate(names):
            agents.append(peer(d / str(i), n))
        keys = [read(a[2]) for a in agents]
        now = int(time.time())
        challenge = [
            TAG,
            "discover/1",
            secrets.token_hex(32),
            keys[0],
            secrets.token_hex(32),
            "rail/1",
        ]
        cards = []
        prices = [0, 150000, 210000]
        if secrets.randbits(1):
            prices[1:] = reversed(prices[1:])
        for i in (1, 2):
            send(
                agents[i][1],
                json.dumps(dict(discover=challenge, cost=prices[i], until=now + 60)),
            )
            cards.append(read(agents[i][2]))
        eligible = set(keys[1:])
        selected = choose(cards, eligible, challenge, now, 200000)
        require(
            selected
            == choose(cards[::-1] + cards[:1], eligible, challenge, now, 200000)
        )
        require(choose(cards, eligible, challenge, now, 1000) is None)
        for args in [
            (cards, eligible, challenge, now + 60),
            (cards, set(), challenge, now),
            (cards, eligible, challenge[:-1] + ["schedule/1"], now),
            ([cards[0].replace("claim-only", "ABFT")], eligible, challenge, now),
        ]:
            try:
                choose(*args, 200000)
            except ValueError:
                pass
            else:
                raise AssertionError("unsafe discovery")
        amount, key = selected
        k = keys.index(key)
        base = [
            TAG,
            BIND,
            challenge[2],
            keys[0],
            key,
            challenge[4],
            challenge[5],
            "32.42",
            str(now + 60),
        ]
        c = dict(base=base, now=now, until=now + 60, limit=amount)
        send(agents[0][1], json.dumps(dict(c, role="buyer", outside=200000)))
        send(agents[k][1], json.dumps(dict(c, role="seller", cost=prices[k])))
        lines = []
        for n in range(5):
            sender, receiver = (0, k) if n % 2 == 0 else (k, 0)
            line = read(agents[sender][2])
            verify(line, c, n, lines[-1] if n else "")
            if n:
                require(number(parse(line)[10]) == amount)
            lines.append(line)
            send(agents[receiver][1], line)
        for n in (0, k):
            require(
                agents[n][0].wait(15) == 0
                and (d / str(n) / "journal").read_text().splitlines() == lines
            )
        out = dict(
            challenge=challenge,
            allowed=sorted(eligible),
            cards=cards,
            selection=selected,
            now=now,
            consumer=downstream(base, parse(lines[3])[12], digest(lines[0])),
            frames=lines,
        )
        (d / "experiment.json").write_text(json.dumps(out))
        return dict(price=amount, roles=[names[0], names[k]], checks=4)
    finally:
        for p, s, f in agents:
            f.close()
            s.close()
            if p.poll() is None:
                p.kill()
            p.wait(10)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    root.mkdir()
    print(json.dumps([exercise(root / str(i), bool(i)) for i in range(2)]))
