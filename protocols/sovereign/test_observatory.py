# Copyright (c) 2026 Libra2 Contributors
# SPDX-License-Identifier: Apache-2.0
"""No native chain or network required for these projection tests."""
import json
from pathlib import Path
import tempfile
import unittest

from observatory import ASSET, collect, consensus, encoded, page


class ReadOnlyTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.d = self.root / "z-x-fixed-1"
        self.d.mkdir()
        self.put("deployment", {"anchor": {"chain": 4}, "address": "SECRET"})
        self.put("events", [{"event": "committee", "seconds": 2, "credential": "SECRET"},
                            {"event": "</script><script>SECRET", "seconds": 10}])

    def put(self, name, obj):
        (self.d / (name + ".json")).write_text(json.dumps(obj))

    def test_projection_drops_private_wallet_and_unknown_fields(self):
        self.put("wallet", {"asset": ASSET, "records": {"SECRET": {}}, "spent": 123})
        self.put("receipts", [{"asset": ASSET, "chain_id": 4, "permit": "SECRET",
                               "tx_hash": "f" * 64, "id": "a" * 64, "service": "SECRET"}])
        export = collect(self.root)
        run = export["runs"][0]
        self.assertFalse(run["wallet"])
        self.assertEqual(run["events"], [{"event": "committee", "seconds": 2}])
        self.assertEqual(len(run["receipts"]), 1)
        self.assertNotIn("SECRET", encoded(export))
        self.assertNotIn(b"SECRET", page(export))

    def test_copy_cannot_follow_links(self):
        (self.root / "z-x-adaptive-2").symlink_to(self.d)
        file = self.root / "unrelated"
        file.write_text(json.dumps({"asset": ASSET, "state": "ACTIVE", "spent": 100}))
        (self.d / "wallet.json").symlink_to(file)
        runs = collect(self.root)["runs"]
        self.assertEqual(len(runs), 1)
        self.assertFalse(runs[0]["wallet"])

    def test_incomplete_wrong_chain_and_invalid_values(self):
        self.put("deployment", {"anchor": {"chain": 1}})
        self.assertFalse(collect(self.root)["runs"])
        self.put("deployment", {"anchor": {"chain": 4}})
        self.put("events", [{"event": "committee", "seconds": float("nan")}])
        self.assertFalse(collect(self.root)["runs"])
        (self.d / "events.json").write_text("[{")
        self.assertFalse(collect(self.root)["runs"])

    def test_offline_artifact_rejects_network(self):
        doc = page(collect(self.root))
        self.assertEqual(doc.count(b"</script>"), 1)
        self.assertIn(b"connect-src 'none'", doc)
        self.assertNotIn(b"<script src", doc)
        self.assertIn(b"connect-src 'self'", page(collect(self.root), True))
        self.assertNotIn("</script>", encoded({"name": "</script>"}))

    def test_compact_addresses_preserve_observations(self):
        rows = [{"epoch": 4, "round": 9, "replicas": {"0": ["0x11", False]}}]
        self.assertEqual(consensus({"rounds": rows})["rounds"][0]["replicas"]["0"],
                         ["0x" + "11".zfill(64), False])


if __name__ == "__main__":
    unittest.main()
