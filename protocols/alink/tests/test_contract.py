from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from alink.codec import decode
from alink.v2 import DOMAIN
from alink.wallet import _check
from contract import export
from vectors_v2 import vectors


class Contract(unittest.TestCase):
    def test_public_signature_vector(self):
        vector = decode((Path(__file__).parents[1] / "docs/v2-vector.json").read_bytes())
        req = vector["request"]
        signature = req.pop("signature")
        _check(vector["public_key"], [DOMAIN, req], signature)
        with self.assertRaises(ValueError):
            _check(vector["public_key"], [DOMAIN, dict(req, method="intent.commit")], signature)

    def test_method_coverage_and_fresh_vectors(self):
        schema = export()
        with TemporaryDirectory() as tmp:
            samples = vectors(Path(tmp))["examples"]
        for method, case in samples.items():
            for key, data in (("params", case["request"]["params"]), ("result", case["response"]["result"])):
                spec = schema[method][key]
                expected = [set(shape["required"]) for shape in spec.get("oneOf", [spec])]
                self.assertIn(set(data), expected, (method, key))
