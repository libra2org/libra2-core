"""Cross-client conformance, including negative wire and signing cases."""

from pathlib import Path
import os, sys, json, time, tempfile, unittest, subprocess
from cryptography.exceptions import InvalidSignature
from channel import Channel, Key, V, encode, check, digest, public, uint, word
from common19 import evaluate
from drain import SettlementWindow


class Profile(unittest.TestCase):
    def test_late_earned_order(self):
        window = SettlementWindow()
        jobs = [{"id": "a", "state": "3"}]
        self.assertFalse(window.ready(jobs, 0))
        self.assertFalse(window.ready(jobs, 7_000_000))
        jobs.append({"id": "b", "state": "1"})
        for state in ("1", "2", "5"):
            jobs[-1]["state"] = state
            self.assertFalse(window.ready(jobs, 38_000_000))
        jobs[-1]["state"] = "3"
        self.assertFalse(window.ready(jobs, 39_000_000))
        self.assertFalse(window.ready(jobs, 68_999_999))
        self.assertTrue(window.ready(jobs, 69_000_000))

    def test_fast_refund_resets_window(self):
        window = SettlementWindow()
        self.assertFalse(window.ready([], 1))
        self.assertFalse(window.ready([], 1))
        refund = [{"id": "b", "state": "4"}]
        self.assertFalse(window.ready(refund, 30_000_001))
        self.assertTrue(window.ready(refund, 60_000_001))

    def test_clients(self):
        for a, b in [(48, 50), (48, 51), (10, 10), (89, 89)]:
            args = [
                "offer",
                "01" * 32,
                "02" * 32,
                "03" * 32,
                "04" * 32,
                "1",
                str(a),
                str(b),
                "220000",
            ]
            expected = dict(
                terms=digest(args), net=210000, code=1 if a + b <= 98 else 2
            )
            for lang in ["python", "typescript", "rust"]:
                self.assertEqual(evaluate(lang, args), expected)

    def test_bad_offers(self):
        valid = [
            "offer",
            "01" * 32,
            "02" * 32,
            "03" * 32,
            "04" * 32,
            "1",
            "32",
            "50",
            "120000",
        ]
        for i, bad in [
            (4, valid[3]),
            (1, "X" * 64),
            (6, "010"),
            (7, "90"),
            (8, "650001"),
        ]:
            fields = list(valid)
            fields[i] = bad
            for lang in ["python", "typescript", "rust"]:
                with self.assertRaises(ValueError):
                    evaluate(lang, fields)

    def test_numbers(self):
        for i in (0, 2**53 - 1, 2**53, 2**53 + 1, 2**64 - 1):
            self.assertEqual(uint(str(i)), i)
        for v in ("+0", "-1", "01", "1.2", "", None, True, "1\n", str(2**64)):
            with self.assertRaises(ValueError):
                uint(v)

    def test_channel(self):
        prev = Path.cwd()
        pin = "23" * 32
        with tempfile.TemporaryDirectory() as temp:
            os.chdir(temp)
            seen = []

            def call(k, m, a):
                seen.append(m)
                return ["100"]

            server = Channel(pin, call)
            server.start()
            try:
                k = Key.generate()
                msg = [
                    V,
                    pin,
                    public(k),
                    server.key,
                    "01" * 16,
                    str(int(time.time()) + 40),
                    "price",
                ]

                def signed(q):
                    return encode(q + [k.sign(encode(q)).hex()])

                data = signed(msg)
                ans = server.answer(data)
                self.assertEqual(server.answer(data), ans)
                self.assertEqual(seen, ["price"])
                self.assertEqual(
                    json.loads(server.answer(signed(msg + ["other"])))[8], "CONFLICT"
                )
                with self.assertRaises(InvalidSignature):
                    server.answer(data.replace(b"price", b"other"))
                with self.assertRaises(ValueError):
                    server.answer(b" " + data)
                for i, v in [
                    (0, "1.0.0-rc.1"),
                    (1, "00" * 32),
                    (3, "00" * 32),
                    (4, ""),
                    (5, "0"),
                ]:
                    x = list(msg)
                    x[i] = v
                    with self.assertRaises(ValueError):
                        server.answer(signed(x))
                self.assertEqual(
                    server.call([server.key, server.url, server.cert], "price"), ["100"]
                )
                with self.assertRaises(ValueError):
                    server.call([server.key, server.url, "00" * 32], "price")
            finally:
                server.server.shutdown()
                server.server.server_close()
                os.chdir(prev)


if __name__ == "__main__":
    unittest.main()
