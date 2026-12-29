"""No chain writes here. Wire fixtures acknowledge deliberately synthetic bytes."""
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest

from alink.relay import Relay
from alink.service import Service, RpcError, initialize
from alink.wallet import prove
from .test_native import INDEX, TX


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Libra2-Chain-Id", self.server.net)
        self.send_header("X-Libra2-Epoch", "2")
        self.send_header("X-Libra2-Ledger-Version", "100")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.send_json(200, INDEX)

    def do_POST(self):
        self.server.calls.append((self.path, self.headers["Content-Type"],
                                  self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_json(self.server.code, {"hash": self.server.digest, **self.server.extra})


class TestRelay(unittest.TestCase):
    def setUp(self):
        self.s = s = HTTPServer(("127.0.0.1", 0), Handler)
        s.calls, s.net, s.digest, s.code, s.extra = [], "4", TX, 202, {}
        worker = Thread(target=s.serve_forever, args=(0.01,), daemon=True)
        worker.start()
        self.addCleanup(s.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(s.shutdown)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        self.root = d/"state"
        initialize(self.root)
        self.out = d/"outbox"
        self.out.mkdir()
        self.pin = "fe"*32
        api = f"127.0.0.1:{s.server_port}"
        for name, obj in [("pin", self.pin), ("deployment", {"anchor": {"chain": 4}, "api": api}),
                          ("tx-3", [0, TX])]:
            (self.out/(name+".json")).write_text(json.dumps(obj))
        self.data = b"dummy transaction for wire test"
        (self.out/"signed-3.bcs").write_bytes(self.data)
        base = "http://"+api+"/v1"
        self.api = Service(self.root, node=base, relay=Relay(base, self.out, self.pin))
        self.args = {"tx_hash": TX, "bcs_sha256": sha256(self.data).hexdigest(),
                     "revision": 3, "native_pin": self.pin}

    def submit(self, **kw):
        params = prove(self.root/"agents/buyer.key", self.api.trust, "buyer",
                       "native.relay", {**self.args, **kw})
        return self.api.call("native.relay", params)

    def test_wire_and_lost_ack(self):
        res = self.submit()
        self.assertFalse(res["finality_verified"])
        self.assertEqual(res["status"], "SUBMITTED")
        self.s.digest = "0x"+"ff"*32
        self.assertEqual(self.submit()["status"], "UNKNOWN")
        self.s.code = 409
        self.assertEqual(self.submit()["status"], "UNKNOWN")
        self.assertEqual(self.s.calls, [("/v1/transactions",
                         "application/x.libra2.signed_transaction+bcs", self.data)]*3)
        self.assertEqual(self.api.call("ledger.audit", {})["height"], 0)

    def test_typed_and_bare_acknowledgements(self):
        self.assertEqual(self.submit()["status"], "SUBMITTED")
        self.s.extra = {"type": "pending_transaction"}
        self.assertEqual(self.submit()["status"], "SUBMITTED")
        self.s.extra = {"type": "user_transaction"}
        self.assertEqual(self.submit()["status"], "UNKNOWN")

    def test_no_implicit_authority(self):
        self.assertRaises(RpcError, self.api.call, "native.relay", self.args)
        for wrong in (dict(revision="../1"), dict(native_pin="ed"*32), dict(bcs_sha256="ee"*32),
                      dict(tx_hash="0x"+"aa"*32), dict(url="x")):
            self.assertRaises(RpcError, self.submit, **wrong)
        self.s.net = "1"
        self.assertRaises(RpcError, self.submit)
        self.s.net = "4"
        (self.out/"keys").touch()
        self.assertRaises(RpcError, self.submit)
        self.assertFalse(self.s.calls)
