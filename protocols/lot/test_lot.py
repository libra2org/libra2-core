import unittest
from audit14 import *
from intelligence import value
from research import shocks, simulate, rename
from agent_exchange import profile, decode


class Rules(unittest.TestCase):
    def test_profile(self):
        self.assertEqual(profile({}), "0.5.0")
        self.assertEqual(profile({"alink": VERSION}), VERSION)
        for version in ("0.4.0", None, "", 6):
            self.assertRaises(ValueError, profile, dict(alink=version))
        for data in (b'{"a":1,"a":2}', b'{"b":1,"a":2}', b'{"x":true}', b"[1.0]"):
            self.assertRaises(ValueError, decode, data)

    def test_wallet(self):
        w = dict(
            cash=4000000,
            reserve=3650000,
            held=0,
            spent=0,
            ceiling=3900000,
            active=1,
            revision=2,
        )
        for cash in (1000000, 3900000, 4000000):
            for price in (1, 349999, 350000, 350001, 500000):
                for gas in (19999999, 20000000):
                    r = affordable(dict(w, cash=cash), price, gas)
                    self.assertEqual(
                        r["approved"], gas >= 20000000 and cash - price >= 3650000
                    )
        self.assertFalse(
            affordable(dict(w, held=3800000), 150000, 20000000)["approved"]
        )

    def test_receipt(self):
        a = dict(
            pin="x",
            profile=VERSION,
            lot=0,
            revision=1,
            seller="mill",
            fee=60000,
            admin=20000,
            pieces=2,
            source="0" * 64,
            deadline=500,
            consumer="none",
            wallet=0,
            mandate=1,
            method="cut-v1",
            length=42,
            rate=1000,
            primary="primary",
            backup="backup",
            enterprise="admin",
        )
        d = dict(units=2, parts=[20, 20], loss=2, artifact=artifact(digest(a), 2))

        def check_result(x, y):
            return service(
                dict(actor="backup", domain="x"),
                "verify.request",
                dict(agreement=x, delivery=y),
            )["result"]

        self.assertEqual(check_result(a, d), 2000)
        for k, v in [("loss", 1), ("parts", [10, 30]), ("artifact", "01" * 32)]:
            self.assertEqual(check_result(a, dict(d, **{k: v})), 0)
        for k, v in [
            ("pin", "y"),
            ("length", 41),
            ("primary", "backup"),
            ("fee", 1),
            ("extra", "sign"),
        ]:
            self.assertRaises(ValueError, check_result, dict(a, **{k: v}), d)

    def test_proposals(self):
        self.assertEqual(mcp("inventory.discover", dict(grade=1))["kind"], "proposal")
        for m, p in [
            ("sign", {}),
            ("reserve", {}),
            ("inventory.discover", dict(grade=-1)),
            ("link.negotiate", dict(version="0.5.0")),
        ]:
            self.assertRaises(ValueError, mcp, m, p)
        x = dict(
            lengths=dict(mill=21, yard=21, reuse=0),
            need=1,
            rates=dict(mill=70000),
            free=150000,
            bounty=225000,
        )
        plan = dict(mill=1, yard=0, reuse=0)
        self.assertEqual(value(plan, x), 75000)
        for k, v in [("mill", True), ("mill", 2), ("reuse", 1), ("sign", 1)]:
            self.assertRaises(ValueError, value, dict(plan, **{k: v}), x)

    def test_paired_parity(self):
        for i in range(36):
            n, stream = shocks(14001, i)
            c = dict(settlement=20, review=29)
            self.assertEqual(
                simulate("D", n, stream, c), rename(simulate("F", n, stream, c))
            )

    def test_stdio(self):
        from proposal import handle

        def call(name):
            return handle(
                dict(
                    jsonrpc="2.0",
                    id=1,
                    method="tools/call",
                    params=dict(
                        name=name,
                        arguments=dict(
                            method="link.negotiate", params=dict(version=VERSION)
                        ),
                    ),
                )
            )

        self.assertRaises(ValueError, call, "sign")
        self.assertIn("proposal", call("lot_proposal")["result"]["content"][0]["text"])

    def test_interface(self):
        self.assertEqual(contract(), read(BASE, "spec"))
        self.assertRaises(ValueError, market, "00")


if __name__ == "__main__":
    unittest.main()
