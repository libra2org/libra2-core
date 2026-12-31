"""Public fixtures only. No access to the scored sample."""

import copy
import unittest
from pathlib import Path
from cryptography.exceptions import InvalidSignature
from terms import canonical, validate, negotiate, PROFILE
from readiness import inventory
from study import get
from policy import witness, shortlist, serial, ZERO, demand
from economics21 import Escrow, controls
from model import explore

V = get(Path(__file__).with_name("vectors.json"))


class Industry(unittest.TestCase):
    def test_packet(self):
        self.assertEqual(negotiate(["rc.2", PROFILE]), PROFILE)
        for bad in ([], ["rc.2"], "0.21", [PROFILE] * 9):
            with self.assertRaises(ValueError):
                negotiate(bad)
        envelope = canonical(V["rows"])

        def accept(blob=envelope, scope=V["scope"], now=20, cap=190000, used=()):
            return validate(blob, scope, now, cap, used)

        self.assertEqual(accept(), (V["digest"], V["price"]))
        for kwargs in [
            dict(now=120),
            dict(cap=184999),
            dict(used=[V["scope"]["nonce"]]),
            dict(blob=envelope + b" "),
            dict(blob=canonical(V["rows"][::-1])),
            dict(blob=b"[" * 10000),
        ]:
            with self.assertRaises(ValueError):
                accept(**kwargs)
        for k, v in V["scope"].items():
            scope = dict(V["scope"])
            scope[k] = v + 1 if type(v) == int else ZERO
            with self.assertRaises(ValueError):
                accept(scope=scope)
        for i in range(3):
            altered = copy.deepcopy(V["rows"])
            altered[i]["signature"] = "00" * 64
            with self.assertRaises(InvalidSignature):
                accept(canonical(altered))

    def test_witness(self):
        v = V["consumer"]
        for i, stage in enumerate(("blanks", "finished", "assembled"), 1):
            self.assertEqual(list(witness(i, v["a"], v["b"])), v[stage])
        for a, b in ((10, 83), (10, True), (9, 11)):
            with self.assertRaises(ValueError):
                witness(1, a, b)
        for i in range(256):
            g = demand(str(i), 0, "east")
            self.assertLessEqual(sum(witness(1, g["a"], g["b"])) + 2, 100)

    def test_control(self):
        e = Escrow()
        self.assertTrue(e.accept("job", "west", 400000))
        with self.assertRaises(ValueError):
            e.accept("job", "east", 400000)
        self.assertTrue(e.release("job"))
        self.assertFalse(e.release("job"))
        self.assertEqual(
            controls([("west", 1, 30, 50, "mill", 400000)])["replicaRetryRejections"], 6
        )

    def test_policy(self):
        asks = {"first": 130000, "second": 160000}
        self.assertEqual(shortlist(asks, 200000, 200000, {}), "first")
        self.assertEqual(shortlist(asks, 200000, 200000, {"first": [0, 1]}), "second")
        self.assertIsNone(shortlist(asks, 200000, 129999, {}))
        self.assertNotEqual(
            serial(ZERO, ZERO, 1, ZERO, ZERO), serial(ZERO, ZERO, 2, ZERO, ZERO)
        )
        self.assertGreater(explore()["states"], 50)

    def test_self_report(self):
        inv = get(Path(__file__).with_name("boundary.json"))
        self.assertIn("shared host", inventory(inv))
        del inv["actors"]["buyer"]
        with self.assertRaises(ValueError):
            inventory(inv)


if __name__ == "__main__":
    unittest.main()
