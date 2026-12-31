"""No live credentials, user assets, network access or commercial inputs."""

from copy import deepcopy
import unittest
from audit21 import transform
from policy import LIMIT, ZERO, demand, shortlist
from turnover import ACCOUNTS, NOMINEES, interruption, opportunity
from inspection21 import inspect
from interrupted import transaction


class Turnover(unittest.TestCase):
    def setUp(self):
        self.a = {name: f"{i:064x}" for i, name in enumerate(ACCOUNTS, 1)}
        self.root = self.a["forge"]
        self.anchor = dict(addresses=self.a, pin=ZERO, kind="loss")
        self.m = dict(
            people=[
                dict(
                    id=self.root,
                    controller=self.root,
                    successor=self.a["heir"],
                    recovering=False,
                    confirmed=False,
                    joined=True,
                    credit=189000,
                    gross=820000,
                    generation=1,
                )
            ],
            jobs=[dict(root=self.root, stage=2, state=5, generation=1, review=0)],
            steward=self.a["steward"],
        )

    def rotate(self, name):
        tx = dict(
            payer=self.a[name], function="rotate", args=["20" + ZERO, "20" + self.root]
        )
        self.m = transform(self.m, None, tx, {}, self.anchor)

    def test_nomination_is_not_control(self):
        self.rotate("heir")
        self.assertEqual(self.m["people"][0]["controller"], self.root)
        with self.assertRaises(ValueError):
            self.rotate("steward")
        self.rotate("heir")
        self.assertTrue(self.m["people"][0]["recovering"])
        with self.assertRaises(ValueError):
            self.rotate("heir")
        self.rotate("steward")
        p = self.m["people"][0]
        self.assertEqual(
            (p["controller"], p["generation"], p["credit"], p["gross"]),
            (self.a["heir"], 2, 189000, 820000),
        )
        self.assertIsNone(
            shortlist(
                {"seller": 181000}, 205000, min(p["credit"], LIMIT - p["gross"]), {}
            )
        )
        with self.assertRaises(ValueError):
            self.rotate("steward")

    def test_consent(self):
        for name in ["reserve", "steward", "forge", "forge-finish"]:
            with self.assertRaises(ValueError):
                self.rotate(name)

    def test_an_unrelated_refund_is_not_a_trigger(self):
        self.rotate("heir")
        old = deepcopy(self.m)
        for field, val in [
            ("root", self.a["mill"]),
            ("stage", 1),
            ("state", 1),
            ("state", 4),
            ("generation", 2),
            ("review", 42),
        ]:
            self.m = deepcopy(old)
            self.m["jobs"][0][field] = val
            self.assertIsNone(interruption(self.m, self.root))
            with self.assertRaises(ValueError):
                self.rotate("heir")

    def test_signer_layout(self):
        from itertools import permutations
        from continuity import signer_layout
        from policy import FIRMS
        from turnover import OFFICES

        for layout in permutations(["typescript", "python", "rust"]):
            trial = signer_layout("crash", layout)
            self.assertEqual(trial[(OFFICES + FIRMS).index("west") % 3], "python")
            self.assertCountEqual(trial, layout)
            self.assertEqual(signer_layout("open", layout), list(layout))

    def test_accounts_and_limits(self):
        self.assertEqual(len(set(ACCOUNTS)), 29)
        self.assertTrue(set(NOMINEES).isdisjoint(NOMINEES.values()))
        self.assertEqual(len(set(NOMINEES.values())), len(NOMINEES))

    def test_unconditioned_demand(self):
        for shift in range(6):
            for n in ("east", "west"):
                self.assertEqual(
                    demand("fixture", shift, n),
                    opportunity("fixture", shift, n, "open"),
                )

    def test_absent_or_oversize_evidence(self):
        self.assertIsNone(inspect(None, None, None, None, None, None))
        for raw in (b"", b"x" * (8 * 1024 * 1024 + 1), "ok"):
            with self.assertRaises(ValueError):
                inspect(raw, None, None, None, None, None)

    def test_replay_is_chronological_and_exactly_once(self):
        import json
        from comparison21 import Book, Ed25519PrivateKey
        from cryptography.exceptions import InvalidSignature

        keys = [Ed25519PrivateKey.generate() for _ in range(2)]
        b = Book(
            ["east", "west"],
            dict(zip(["east", "forge"], [k.public_key() for k in keys])),
        )

        def apply(version, op, **kw):
            j = dict(
                root="east",
                supplier="forge",
                stage=1,
                price=240000,
                id="fixture",
                a=40,
                b=20,
                state=1,
                result=0,
                right=0,
                review=0,
            )
            j.update(kw)
            raw = json.dumps(["pin", version, op, j]).encode()
            return b.consume(raw, [k.sign(raw) for k in keys])

        self.assertTrue(apply(1, "book"))
        self.assertFalse(apply(1, "book"))
        with self.assertRaises(ValueError):
            apply(1, "book", price=500000)
        with self.assertRaises(ValueError):
            apply(2, "pay", state=4, result=43, right=24, review=30)
        self.assertTrue(apply(2, "return", state=5))
        self.assertEqual(
            (b.credit["east"], b.gross["east"], b.fees), (LIMIT, 240000, 0)
        )
        with self.assertRaises(InvalidSignature):
            b.consume(
                b'["pin",3,"book",{"root":"east","supplier":"forge"}]', [b"", b""]
            )

    def test_upper_bound_can_save_capacity_for_later(self):
        from comparison21 import bound

        rows = [
            dict(
                customer="west",
                need=dict(local=950000, value=v),
                quotes={"forge": 600000},
            )
            for v in (650000, 920000)
        ]
        self.assertEqual(bound(rows), 320000)

    def test_immutable_pending_identity(self):
        self.assertEqual(
            transaction(bytes(range(40))),
            "72a06ed283e68bd8147df2236608fae240986302f21a110256a7fe9e5caf3ecc",
        )
        self.assertNotEqual(
            transaction(bytes(range(40))), transaction(bytes(range(41)))
        )


if __name__ == "__main__":
    unittest.main()
