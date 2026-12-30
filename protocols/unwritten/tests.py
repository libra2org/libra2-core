"""Cross-language cold-start participant and conformance tests."""

from packets import *
import tempfile, unittest
from nacl.signing import SigningKey
from nacl.exceptions import BadSignatureError


class Conformance(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.folder = tempfile.TemporaryDirectory()
        os.chdir(self.folder.name)
        key = SigningKey.generate()
        Path("channel").write_bytes(bytes(key))
        self.config = dict(keys=dict(fab=bytes(key.verify_key).hex()), pin="f" * 64)

    def tearDown(self):
        os.chdir(self.old)
        self.folder.cleanup()

    def message(self, method, args):
        return dict(
            actor="fab",
            method=method,
            profile=VERSION,
            pin=self.config["pin"],
            id="session-0",
            reference=digest([method, args]),
            args=args,
        )

    def test_conversation(self):
        for op, args, expected in [
            ("publish", [11], 11),
            ("bid", [5, 105, 100, 1, 1], 500),
            ("bid", [6, 105, 100, 0, 1], 0),
            ("buy", [0, 500, 700], 2),
            ("reviewer", [0, 0, 0], 0),
            ("quote", [500, 800, 400], 0),
            ("quote", [500, 800, 500], 740),
            ("produce", [2, 90501, 0], 10509),
            ("inspect", [2, 90501, 10109], 0),
            ("inspect", [2, 90501, 10509], 1),
            ("recover", [0, 100, 3], 0),
            ("operate", [50, 70, 60], 4),
            ("operate", [90, 70, 60], 3),
        ]:
            msg = self.message(op, args)
            packets = [invoke(lang, msg)[0] for lang in LANG]
            self.assertEqual(len(set(map(digest, packets))), 1)
            self.assertEqual(verify(self.config, "fab", msg, packets[0]), expected)

    def test_invalid(self):
        msg = self.message("operate", [8, 9, 100])
        for lang in LANG:
            for bad in (
                dict(profile="0.6.0"),
                dict(args=[-1, 5, 1]),
                dict(pin="f"),
                dict(args=[True, 1, 2]),
                dict(method="sign"),
            ):
                with self.assertRaises(ValueError):
                    invoke(lang, dict(msg, **bad))
            packet = invoke(lang, msg)[0]
            with self.assertRaises(ValueError):
                verify(dict(self.config, pin="1" * 64), "fab", msg, packet)
            packet["body"]["value"] = 2
            with self.assertRaises(BadSignatureError):
                verify(self.config, "fab", msg, packet)

    def test_document(self):
        self.assertEqual(spec(), load(HERE / "spec.json"))


class Limits(unittest.TestCase):
    def test_memory(self):
        from topology import permissions, check

        full = {
            "constitution",
            "finance",
            "verification",
            "operations",
            "commerce",
            "experience",
        }
        for k in full:
            allowed = permissions(full - {k})
            self.assertEqual("evaluate new demand" in allowed, k == "experience")
            self.assertEqual(
                "relay finalized obligations" in allowed,
                k in ("experience", "operations", "commerce"),
            )
        plan = dict(groups=dict(roles=["a", "b"]), pin="0" * 64)
        row = dict(host="one", admin="one", custody="one", pin=plan["pin"])
        with self.assertRaises(ValueError):
            check(plan, dict(a=row, b=row))

    def test_locked_assets(self):
        from evidence import invariant

        roles = list(range(18))
        m = dict(
            roles=roles,
            manager=0,
            generation=1,
            mode=1,
            stock=[dict(remaining=99)],
            jobs=[],
            cash=3200000,
            reserve=3200000,
            uncertain=240000,
            standby=50000,
            spent=510000,
            revenue=0,
            issued=120,
            output=0,
            loss=0,
            damaged=21,
        )
        invariant(m)
        for k, v in [
            ("manager", 1),
            ("uncertain", 0),
            ("cash", 0),
            ("spent", 0),
            ("generation", 2),
            ("damaged", 0),
            ("issued", 119),
        ]:
            with self.assertRaises(ValueError):
                invariant(dict(m, **{k: v}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
