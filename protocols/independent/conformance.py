"""Run all pairs with fresh credentials. Never use a live agent key for this test."""

import json
import os
import select
import subprocess as sp
import sys
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path

import federation as f

BASE = Path(__file__).resolve().parent
COMMANDS = dict(
    python=[sys.executable, "-B", BASE / "federation.py"],
    typescript=[
        "node",
        "--no-warnings",
        "--experimental-strip-types",
        BASE / "gateway.mts",
    ],
    rust=[os.environ.get("ALINK_RUST", BASE / "rust/target/debug/alink-federation")],
)


@contextmanager
def service(folder, language="python"):
    p = sp.Popen(COMMANDS[language] + [folder], stdout=sp.PIPE)
    try:
        f.require(select.select([p.stdout], [], [], 10)[0], "startup deadline")
        yield int(p.stdout.readline())
    finally:
        p.terminate()
        try:
            p.wait(4)
        except sp.TimeoutExpired:
            p.kill()
            p.wait()
        p.stdout.close()


def denied(fn):
    try:
        fn()
    except (ValueError, f.InvalidSignature, OSError):
        return
    raise AssertionError("accepted invalid operation")


def matrix(root):
    group = f.issue(root, [*COMMANDS, "backup", "reader"])
    out = {}
    with ExitStack() as stack:
        ports = {
            lang: stack.enter_context(service(root / lang, lang)) for lang in COMMANDS
        }
        for server, port in ports.items():
            price = group["peers"][server]["price"]
            expected = [dict(version=f.VERSION), dict(price=price, service="layout")]
            for client, cmd in COMMANDS.items():
                if client == "python":
                    results = [
                        f.call(root / client, port, server, m, p)
                        for m, p in zip(f.METHODS, [{}, dict(service="layout")])
                    ]
                else:
                    results = [
                        json.loads(s)
                        for s in sp.check_output(
                            [*cmd, root / client, str(port), server], timeout=12
                        ).splitlines()
                    ]
                f.require(results == expected)
                out[client + "->" + server] = results
            d = root / "reader"
            c, k = f.config(d)
            req = f.request(c, k, server, "link.negotiate", {})
            send = lambda x: f.call(d, port, server, "", {}, packet=x)
            f.require(send(req) == expected[0])
            denied(lambda: send(req))
            for diff in [
                dict(domain="0" * 64),
                dict(to="unknown"),
                dict(version="0.2.0"),
                dict(method="wallet.sign"),
                dict(expires=1),
                dict(extra=1),
                dict(id="g" * 32),
            ]:
                body = f.request(c, k, server, "link.negotiate", {})["body"]
                body.update(diff)
                denied(lambda: send(f.sign(k, body)))
            denied(
                lambda: send(
                    f.request(*f.config(root / "backup"), server, "link.negotiate", {})
                )
            )
            denied(
                lambda: send(
                    dict(
                        f.request(c, k, server, "link.negotiate", {}),
                        signature="00" * 64,
                    )
                )
            )
            reply = f.result(*f.config(root / server), req, expected[0])
            denied(
                lambda: f.accept(
                    c, server, f.request(c, k, server, "link.negotiate", {}), reply
                )
            )
            f.require(
                send(f.request(c, k, server, "link.negotiate", {})) == expected[0]
            )
    return out


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(matrix(Path(tmp) / "lab")))
