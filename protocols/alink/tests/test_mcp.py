"""ALink MCP handshake, tool isolation and independent client interoperability."""

import io
import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from client import Client, ResponseError
from mcp_bridge import Bridge, MAX_LINE, PROTOCOL, serve

ROOT = Path(__file__).resolve().parents[1]
PROPOSAL = {"request_id": "demo-request-01", "recipient": "supplier",
            "purpose": "layout", "amount": 5}


def request(method, params=None, rid=1):
    req = {"jsonrpc": "2.0", "method": method, "params": {} if params is None else params}
    if rid is not None:
        req["id"] = rid
    return req


def initialize(revision=PROTOCOL):
    return request("initialize", {"protocolVersion": revision, "capabilities": {},
                                  "clientInfo": {"name": "probe", "version": "1"}})


READY = request("notifications/initialized", rid=None)


def call(name, args, rid="x"):
    return request("tools/call", {"name": name, "arguments": args}, rid)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.service = Mock()
        self.bridge = Bridge(self.service)
        self.handle = self.bridge.handle

    def ready(self):
        self.handle(initialize())
        self.assertIsNone(self.handle(READY))

    def test_lifecycle(self):
        self.assertIn("error", self.handle(request("tools/list")))
        self.assertIn("error", self.handle(request("initialize")))
        self.assertEqual(self.handle(initialize("unsupported"))["result"]["protocolVersion"], PROTOCOL)
        self.assertEqual(self.handle(request("ping"))["result"], {})
        self.assertIn("error", self.handle(request("tools/list")))
        self.assertIsNone(self.handle(READY))
        self.assertIn("error", self.handle(initialize()))
        tools = self.handle(request("tools/list"))["result"]["tools"]
        self.assertEqual({tool["name"] for tool in tools}, {
            "alink_discover", "alink_agent", "alink_balance", "alink_resolve",
            "alink_prepare", "alink_receipt", "alink_verify"})
        self.assertTrue(all(t["inputSchema"]["additionalProperties"] is False for t in tools))
        self.service.call.assert_not_called()

    def test_allowlist_and_no_notifications_as_tools(self):
        self.ready()
        for forbidden in ("intent.commit", "alink_commit", "message.send", "alink_send", "message.list", "alink_inbox",
                          "sign", "wallet.export", "rpc", [], None):
            self.assertIn("error", self.handle(call(forbidden, {})))
        self.assertIn("error", self.handle(request("intent.commit")))
        self.assertIsNone(self.handle(call("alink_prepare", PROPOSAL, rid=None)))
        self.service.call.assert_not_called()

    def test_schema_strictness(self):
        self.ready()
        for bad in [dict(PROPOSAL, amount=n) for n in (True, -5, 0, 1.0, "5")] + [
            dict(PROPOSAL, _meta={"sender": "x"}), dict(PROPOSAL, op="commit"),
            dict(PROPOSAL, purpose=""), [], {}, None,
        ]:
            self.assertEqual(self.handle(call("alink_prepare", bad))["error"]["code"], -32602)
        self.assertIn("error", self.handle(call("alink_balance", {"account": "other"})))
        self.assertIn("error", self.handle(call("alink_verify", {"intent_id": False})))
        self.service.call.assert_not_called()

    def test_bad_frames_recover_and_retain_id(self):
        packets = [b"not json", b"\xff", b"[]", b'{"id":0,"id":1}',
                   b'{"method":NaN}', b"x" * (MAX_LINE + 8), json.dumps(request("ping", rid=0)).encode()]
        buf = io.BytesIO()
        serve(self.bridge, io.BytesIO(b"\n".join(packets) + b"\n"), buf)
        frames = [json.loads(line) for line in buf.getvalue().splitlines()]
        self.assertEqual(len(frames), len(packets))
        self.assertTrue(all("error" in item for item in frames[:-1]))
        self.assertEqual(frames[-1], {"jsonrpc": "2.0", "id": 0, "result": {}})

    def test_effective_permissions_and_error_isolation(self):
        self.ready()
        self.service.call.return_value = {"value": 1}
        result = self.handle(call("alink_balance", {}))
        self.assertEqual(result["id"], "x")
        self.assertEqual(result["result"]["structuredContent"], {"value": 1})
        self.service.call.assert_called_once_with("wallet.balance", {})
        self.service.call.side_effect = RuntimeError("sensitive internal detail")
        buf = io.BytesIO()
        serve(self.bridge, io.BytesIO(json.dumps(call("alink_resolve", {"alias": "supplier"})).encode() + b"\n"), buf)
        self.assertNotIn(b"sensitive", buf.getvalue())
        self.assertEqual(json.loads(buf.getvalue())["error"]["code"], -32603)


class StdioTests(unittest.TestCase):
    def test_reject_mismatched_response_id(self):
        with patch("client.subprocess.Popen") as spawn:
            child = spawn.return_value
            child.stdout.readline.return_value = b'{"jsonrpc":"2.0","id":2,"result":{}}\n'
            with Client(".") as client:
                with self.assertRaisesRegex(OSError, "Unexpected"):
                    client.call("link.discover")
                child.kill.assert_called_once()

    @unittest.skipUnless(shutil.which("node"), "Node.js unavailable")
    def test_independent_node_buyer_restarts(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp, "node-demo")
            args = ["--state", str(state)]
            subprocess.run([sys.executable, "-m", "alink", "init", *args], cwd=ROOT,
                           check=True, timeout=10, capture_output=True)
            def invoke():
                proc = subprocess.run(["node", "examples/agent.mjs", *args], cwd=ROOT,
                                      env={**os.environ, "PYTHON": sys.executable},
                                      check=True, timeout=20, capture_output=True)
                return json.loads(proc.stdout)
            result = invoke()
            self.assertEqual(result["status"], "LAB_COMMITTED")
            self.assertTrue(result["lab_quorum_verified"])
            self.assertFalse(result["native_finality"])
            with Client(state) as client:
                balance = client.call("wallet.balance")
                self.assertEqual(result, invoke())
                self.assertEqual(balance, client.call("wallet.balance"))
                receipt = client.call("receipt.get", {"intent_id": result["intent_id"]})
            trust = json.loads((state / "trust.json").read_bytes())
            checks = """
                import {verifyLabCertificate as verify} from './examples/agent.mjs'
                import fs from 'node:fs'
                import assert from 'node:assert/strict'
                const [r, {statement:s, certificate:c}] = JSON.parse(fs.readFileSync(0, 'utf8'))
                assert(verify(r, s, c))
                assert(!verify(r, {...s, height: s.height + 1}, c))
                assert(verify(r, s, {...c, votes:c.votes.slice(0,5)}))
                assert(!verify(r, s, {...c, votes:c.votes.slice(0,4)}))
                assert(!verify(r, s, {...c, votes:Array(5).fill(c.votes[0])}))
            """
            subprocess.run(["node", "--input-type=module", "-e", checks], cwd=ROOT,
                           input=json.dumps([trust["committee"], receipt]).encode(),
                           check=True, timeout=10)

    def test_mcp_to_app_interop(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp, "demo")
            args = ["--state", str(state)]
            subprocess.run([sys.executable, "-m", "alink", "init", *args], cwd=ROOT,
                           check=True, timeout=10, capture_output=True)
            with Client(state) as client:
                before = client.call("wallet.balance")
                expected = client.call("link.discover")
            requests = [initialize(), READY, request("tools/list", rid=2),
                        call("alink_discover", {}, 3), call("alink_prepare", PROPOSAL, 4),
                        call("alink_commit", {}, 5)]
            wire = "".join(json.dumps(req) + "\n" for req in requests).encode()
            run = subprocess.run([sys.executable, "mcp_bridge.py", *args], cwd=ROOT,
                                 input=wire, check=True, timeout=10, capture_output=True)
            replies = [json.loads(line) for line in run.stdout.splitlines()]
            self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4, 5])
            self.assertEqual(replies[2]["result"]["structuredContent"], expected)
            proposal = replies[3]["result"]["structuredContent"]
            self.assertIn("error", replies[4])
            with Client(state) as client:
                self.assertEqual(client.call("intent.prepare", PROPOSAL), proposal)
                self.assertEqual(client.call("wallet.balance"), before)
                with self.assertRaises(ResponseError):
                    client.call("intent.commit", {"intent_id": proposal["intent_id"]})


if __name__ == "__main__":
    unittest.main()
