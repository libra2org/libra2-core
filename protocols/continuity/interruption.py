"""One-shot signer and supervisor interruption in a disposable chain-4 home."""

import os, signal, sys, json, threading, http.client, hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from worker import HOME, Participant, native19, record, check, load


def identity():
    prior = load("pending.json")
    check(prior["q"] == load("authorized.json"))
    raw = bytes.fromhex(prior["raw"])
    tag = hashlib.sha3_256(b"LIBRA::Transaction").digest()
    return hashlib.sha3_256(tag + b"\0" + raw).hexdigest()


def interrupt(phase):
    check(os.getpid() == os.getpgrp())
    with (HOME / "interrupted.json").open("x") as f:
        json.dump(dict(phase=phase, tx=identity()), f)
        f.flush()
        os.fsync(f.fileno())
    os.killpg(os.getpgrp(), signal.SIGKILL)


def drill():
    actor = Participant()
    phase = actor.c["window"]
    check(phase in ("signed", "submitted", "final") and sys.argv[1] in ("bid", "admit"))
    if (HOME / "interrupted.json").exists():
        saved = load("interrupted.json")
        check(saved == dict(phase=phase, tx=identity()))
        actor.urls = actor.urls[1:]
        actor.wallet(actor.name)
        receipt = json.loads((HOME / "record.ndjson").read_text().splitlines()[-1])
        check(
            receipt["event"] == "receipt"
            and receipt["hash"] == saved["tx"]
            and receipt["success"]
            and not (HOME / "pending.json").exists()
        )
        record(
            "reconciled", sdk=actor.c["language"], version=receipt["version"], **saved
        )
        return
    port = native19.restport(actor.urls[0])

    class Gate(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def forward(self):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            raw = None
            headers = {}
            if self.command == "POST":
                check(self.path == "/v1/transactions")
                n = int(self.headers["Content-Length"])
                check(0 < n <= 8192)
                raw = self.rfile.read(n)
                check(raw.hex() == load("pending.json")["raw"])
                if phase == "signed":
                    interrupt(phase)
                headers = {
                    "Content-Type": "application/x.libra2.signed_transaction+bcs"
                }
            else:
                check(
                    self.path in ("/v1", "/v1/")
                    or self.path.startswith(
                        ("/v1/accounts/", "/v1/transactions/by_hash/")
                    )
                )
            conn.request(self.command, self.path, raw, headers)
            r = conn.getresponse()
            data = r.read(1 << 20)
            if raw and phase == "submitted":
                check(
                    200 <= r.status < 300
                    and native19.short(json.loads(data)["hash"]) == identity()
                )
                interrupt(phase)
            self.send_response(r.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            conn.close()

        do_GET = do_POST = forward

    with HTTPServer(("127.0.0.1", 0), Gate) as gate:
        threading.Thread(target=gate.serve_forever, daemon=True).start()
        actor.urls = [f"http://127.0.0.1:{gate.server_port}/v1"]
        original = native19.readproof

        def certified(*args):
            r = original(*args)
            check(
                r["success"]
                and native19.short(r["tx_hash"]) == identity()
                and phase == "final"
            )
            interrupt("final")

        native19.readproof = certified
        getattr(actor, sys.argv[1])()
    raise RuntimeError("fault missed")


if __name__ == "__main__":
    drill()
