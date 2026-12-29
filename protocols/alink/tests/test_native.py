"""Loopback wire fixtures for the native adapter. No live chain is required."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from threading import Thread
import unittest
from unittest.mock import patch

from alink import native


TX = "0x" + "d1" * 32
INDEX = dict(chain_id=4, epoch="2", ledger_version="100", block_height="30",
             ledger_timestamp="1034567890123456")
USER = dict(type="user_transaction", hash=TX, version="99", success=True,
            accumulator_root_hash="0x" + "ef" * 32, gas_used="92", gas_unit_price="100")


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append(self.path)
        self.send_response(self.server.code)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Libra2-Chain-Id", self.server.chain)
        self.send_header("X-libra2-ledger-Version", "100")
        self.send_header("X-Libra2-Epoch", "2")
        self.send_header("Location", "/v1/redirect-target")
        data = self.server.body
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_header("Content-Length", str(self.server.claimed or len(data)))
        self.end_headers()
        self.wfile.write(data)


class NativeTest(unittest.TestCase):
    def setUp(self):
        s = self.server = HTTPServer(("127.0.0.1", 0), _Handler)
        s.calls, s.code, s.body, s.chain, s.claimed = [], 200, USER, "4", None
        self.base = f"http://127.0.0.1:{s.server_port}/v1"
        t = Thread(target=s.serve_forever, args=(0.01,), daemon=True)
        t.start()
        self.addCleanup(s.server_close)
        self.addCleanup(t.join)
        self.addCleanup(s.shutdown)

    def test_read_only_and_never_finality(self):
        self.server.body = INDEX
        with patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:1", "NO_PROXY": ""}):
            n = native.network(self.base)
        self.assertEqual(n["chain_id"], 4)
        self.assertFalse(n["finality_verified"])
        for success in (True, False):
            self.server.body = dict(USER, success=success)
            result = native.observe(self.base, TX)
            self.assertEqual(result["status"], "success" if success else "execution_failure")
            self.assertEqual(result["assurance"], "unverified_rest_observation")
            self.assertFalse(result["finality_verified"])
            self.assertEqual(result["gas"], {"gas_used": "92", "gas_unit_price": "100"})
            self.assertEqual(result["version"], "99")
            self.assertEqual(result["tx_hash"], TX)
            self.assertEqual(result["ledger_version"], "100")
        self.assertEqual(self.server.calls, ["/v1"] + ["/v1/transactions/by_hash/" + TX] * 2)

    def test_unresolved_states(self):
        self.server.body = {"type": "pending_transaction", "hash": TX}
        self.assertEqual(native.observe(self.base, TX)["status"], "pending")
        self.server.code = 404
        self.server.body = {"error_code": "transaction_not_found"}
        result = native.observe(self.base, TX)
        self.assertEqual(result["status"], "unknown")
        self.assertFalse(result["finality_verified"])
        self.server.body = {"error_code": "resource_not_found"}
        self.assertRaises(ValueError, native.observe, self.base, TX)

    def test_no_unpinned_requests(self):
        for url in ("http://localhost:80/v1", "http://127.0.0.1:65536/v1",
                    "http://127.0.0.1:80@invalid.invalid/v1", self.base + "/../",
                    self.base + "?url=test", self.base + "#hi", self.base + "\n", None):
            self.assertRaises(ValueError, native.network, url)
        for h in (TX + "?url=x", TX.upper(), TX[2:], TX[:-2], None, 3, TX + "\n"):
            self.assertRaises(ValueError, native.observe, self.base, h)
        self.assertFalse(self.server.calls)

    def test_no_redirect_or_oversize_or_truncation(self):
        self.server.code = 302
        self.assertRaises(ValueError, native.observe, self.base, TX)
        self.assertEqual(len(self.server.calls), 1)
        self.server.code = 200
        for length in (1 << 22, 500):
            self.server.claimed = length
            self.assertRaises(ValueError, native.observe, self.base, TX)

    def test_reject_wrong_chain_or_inconsistent_metadata(self):
        self.server.chain = "1"
        self.assertRaises(ValueError, native.observe, self.base, TX)
        self.server.chain = "4"
        for body in (dict(INDEX, chain_id=1), dict(INDEX, ledger_version="3")):
            self.server.body = body
            self.assertRaises(ValueError, native.network, self.base)

    def test_reject_malformed_or_unrelated_transactions(self):
        for obj in (dict(USER, success="true"), dict(USER, hash="0x" + "be" * 32),
                    dict(USER, type="genesis_transaction"), dict(USER, version="101"),
                    dict(USER, gas_used="-1"), dict(USER, gas_unit_price=str(1 << 64)),
                    dict(USER, accumulator_root_hash="invalid"), b"[]", b"{bad",
                    b'{"a":NaN}', b'{"a":0,"a":0}'):
            self.server.body = obj
            self.assertRaises(ValueError, native.observe, self.base, TX)


if __name__ == "__main__":
    unittest.main()
