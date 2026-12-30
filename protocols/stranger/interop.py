"""Compare full signed bytes on disposable keys without submitting a transfer."""

import hashlib, os, tempfile, sys, subprocess
from pathlib import Path
from channel import Key, public, word, require, save, digest, encode
from common19 import evaluate

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "market"))
from common import cmds


def vector():
    def fresh(p):
        p.mkdir()
        k = Key.generate()
        (p / "secret").write_bytes(k.private_bytes_raw())
        return hashlib.sha3_256(word(public(k)) + b"\x00").hexdigest()

    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        buyer, seller = fresh(d / "buyer"), fresh(d / "seller")
        pin = "88" * 32
        job = "22" * 32
        offer = ["offer", pin, job, buyer, seller, "1", "48", "50", "220000"]
        terms = digest(offer)
        operations = dict(
            join=["12" * 32],
            order=[job, seller, terms, 1, 48, 50, 220000],
            deliver=[job, terms, 1],
            consume=[job, terms, 1],
        )
        output = {}
        commands = cmds()
        quotes = {n: evaluate(n, offer) for n in commands}
        for r in quotes.values():
            require(r == dict(terms=terms, net=210000, code=1))
        for op, args in operations.items():
            name = "seller" if op == "deliver" else "buyer"
            account = seller if name == "seller" else buyer
            packet = dict(
                port=1,
                fixture=True,
                ops=[op],
                address="0x" + account,
                units=10000,
                pin=pin,
                target="0x" + "77" * 32 + "::lot",
            )
            save(d / name / "mandate.json", packet)
            replies = {}
            for lang, cmd in commands.items():
                for incoming in [pin, "ff" * 32]:
                    req = dict(pin=incoming, fixture=True, op=op, args=[pin, *args])
                    p = subprocess.run(
                        cmd,
                        cwd=d / name,
                        input=encode(req),
                        capture_output=True,
                        timeout=90,
                        env=dict(
                            os.environ,
                            PYTHONPATH=str(root / "libra2-python-sdk"),
                            NODE_OPTIONS="",
                        ),
                    )
                    if incoming != pin:
                        require(p.returncode != 0)
                        continue
                    require(p.returncode == 0, p.stderr[-240:])
                    replies[lang] = bytes.fromhex(p.stdout.decode().strip())
            require(len(set(replies.values())) == 1)
            raw = replies["rust"]
            h = hashlib.sha3_256(
                hashlib.sha3_256(b"LIBRA::Transaction").digest() + b"\x00" + raw
            ).hexdigest()
            output[op] = dict(bcs=raw.hex(), hash=h)
        return dict(
            offer=offer,
            terms=terms,
            transactions=output,
            scope="synthetic signing agreement only",
            pairings=[
                [a, b] for a in commands for b in commands if quotes[a] == quotes[b]
            ],
        )


if __name__ == "__main__":
    print(encode(vector()).decode())
