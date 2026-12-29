"""Process boundary tests. The fixture is not a native proof."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from subprocess import TimeoutExpired

from alink.service import Service, RpcError, initialize
from alink.verifier import ProofClient


class Verifier(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        self.watch = self.work / "watch"
        self.watch.mkdir(mode=0o700)
        self.binary = self.work / "evolution"
        self.binary.write_text("""#!/usr/bin/env python3
from pathlib import Path
import json, sys
_, mode, path, pin, waypoint, revision, tx_hash = sys.argv
directory = Path(path)
assert directory == Path(__file__).parent / 'watch'
assert mode == 'verify-receipt'
out = dict(status='VERIFIED_EXECUTION', native_pin=pin, revision=int(revision),
           version='124', waypoint=waypoint, tx_hash=tx_hash, chain_id=4)
out.update(json.loads((directory / 'edits.json').read_text()))
print(json.dumps(out))
""")
        self.binary.chmod(0o700)
        self.edits = self.watch / "edits.json"
        self.edits.write_text("{}")
        self.args = dict(revision=3, tx_hash="0x"+"cd"*32, native_pin="ef"*32)
        self.waypoint = "0:" + "a3"*32
        self.client = ProofClient(self.binary, self.watch, self.args["native_pin"], self.waypoint)
        self.lab = self.work/"lab"
        initialize(self.lab)
        self.api = Service(self.lab, verifier=self.client)

    def test_only_bound_credential_free_command(self):
        self.assertIn("native.verify", self.api.call("link.discover", {})["methods"])
        r = self.api.call("native.verify", self.args)
        self.assertTrue(r["finality_verified"])
        self.assertEqual(r["version"], "124")
        self.assertEqual(r["assurance"], "genesis_ix_profile_write")
        self.assertEqual(self.api.call("ledger.audit", {})["height"], 0)
        self.assertFalse(self.api.call("ledger.audit", {})["native_finality"])
        self.assertRaises(RpcError, Service(self.lab).call, "native.verify", self.args)

    def test_requested_tx_cannot_be_substituted(self):
        for changes in [dict(revision=4), dict(chain_id=1), dict(version="0"),
                        dict(version=124), dict(native_pin="ff"*32),
                        dict(tx_hash="0x"+"ff"*32), dict(status="SUBMITTED"),
                        dict(extra=1), dict(waypoint="1:"+"ab"*32)]:
            self.edits.write_text(json.dumps(changes))
            with self.assertRaises(RpcError) as ctx:
                self.api.call("native.verify", self.args)
            self.assertEqual(ctx.exception.code, -32010)

    def test_no_rpc_selected_executable_or_pin(self):
        with patch("alink.verifier.subprocess.run") as run:
            for changes in [dict(revision=True), dict(revision=257), dict(tx_hash="--help"),
                            dict(native_pin="cc"*32), dict(binary="/bin/false")]:
                self.assertRaises(RpcError, self.api.call, "native.verify", {**self.args, **changes})
            run.assert_not_called()
            run.side_effect = TimeoutExpired("evolution", 30)
            self.assertRaises(RpcError, self.api.call, "native.verify", self.args)
        self.binary.chmod(0o777)
        self.assertRaises(ValueError, ProofClient, self.binary, self.watch,
                          self.args["native_pin"], self.waypoint)
