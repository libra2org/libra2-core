"""AgentBFT receipt conformance and single-host safety checks."""
import copy
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from alink.abft import certify, create_committee, load_committee, schedule, verify


class Committee(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.reg = create_committee(self.root)
        self.statement = dict(deployment="ab" * 32, height=1, parent="00" * 32, fee=5)

    def test_registry_private_and_stable(self):
        self.assertEqual(self.reg, load_committee(self.root))
        self.assertEqual(len(set(self.reg["keys"])), 7)
        with self.assertRaises(FileExistsError):
            create_committee(self.root)
        for i in range(7):
            key = self.root / "abft" / f"seat-{i}.key"
            self.assertEqual(key.stat().st_mode & 0o077, 0)
            self.assertNotIn(key.read_bytes().hex(), str(self.reg))

    def test_exact_quorum_and_binding(self):
        stmt = self.statement
        cert = certify(self.root, stmt, range(4, -1, -1))
        self.assertEqual(cert, certify(self.root, stmt, range(5)))
        self.assertTrue(verify(self.reg, stmt, cert))
        self.assertFalse(verify(self.reg, stmt, dict(cert, votes=cert["votes"][:4])))
        self.assertFalse(verify(self.reg, stmt, dict(cert, extra=1)))
        for changed in (dict(fee=6), dict(height=2), dict(parent="ff"*32),
                        dict(deployment="de"*32), dict(height=True)):
            self.assertFalse(verify(self.reg, {**stmt, **changed}, cert))
        for seats in (range(4), [0, 1, 2, 3, 3], [False, 1, 2, 3, 4], [0, 1, 2, 3, 7]):
            with self.assertRaises(ValueError):
                certify(self.root, stmt, seats)

    def test_malformed_or_replayed(self):
        cert = certify(self.root, self.statement)
        for bad in (dict(seat=False), dict(seat=0.0), dict(seat=1), dict(seat=-1),
                    dict(signature="00" * 64), dict(signature=None), dict(power=90)):
            edited = copy.deepcopy(cert)
            edited["votes"][0].update(bad)
            self.assertFalse(verify(self.reg, self.statement, edited))
        votes = cert["votes"]
        for altered in (votes[::-1], [votes[0]] * 5, None, [None] * 5):
            self.assertFalse(verify(self.reg, self.statement, dict(cert, votes=altered)))
        for changed in (dict(threshold=40), dict(power=10.0), dict(scheme="native"),
                        dict(keys=self.reg["keys"][::-1]), dict(keys=["ab"*32] * 7)):
            self.assertFalse(verify({**self.reg, **changed}, self.statement, cert))

    def test_conflict_cannot_obtain_fresh_votes(self):
        stmt = self.statement
        cert = certify(self.root, stmt, range(2, 7))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            certify(self.root, dict(stmt, fee=7), range(5))
        # Even seats 0 and 1 remain available for the original statement.
        retry = certify(self.root, stmt)
        self.assertEqual(retry["votes"][2:], cert["votes"])
        for fresh in (dict(stmt, height=2), dict(stmt, deployment="01"*32)):
            self.assertTrue(verify(self.reg, fresh, certify(self.root, fresh)))

    def test_missing_state_fails_closed(self):
        cert = certify(self.root, self.statement)
        (self.root / "abft" / "votes.sqlite3").unlink()
        with self.assertRaises(ValueError):
            certify(self.root, dict(self.statement, fee=6))
        self.assertTrue(verify(load_committee(self.root), self.statement, cert))

    def test_signer_unavailable(self):
        (self.root / "abft" / "seat-6.key").unlink()
        with self.assertRaises(ValueError):
            certify(self.root, self.statement)
        cert = certify(self.root, self.statement, range(6))
        self.assertTrue(verify(self.reg, self.statement, cert))

    def test_concurrent_duplicates_and_conflicting_quorums(self):
        def collect(i):
            stmt = dict(self.statement, fee=5 + i % 2)
            voters = range(2, 7) if i % 2 else range(5)
            try:
                cert = certify(self.root, stmt, voters)
            except ValueError as error:
                self.assertIn("conflicting", str(error))
                return None
            self.assertTrue(verify(self.reg, stmt, cert))
            return cert

        with ThreadPoolExecutor(max_workers=6) as pool:
            outcomes = list(pool.map(collect, range(12)))
        winners = [x for x in outcomes if x]
        self.assertEqual(len(winners), 6)
        self.assertEqual(winners, [winners[0]] * 6)

    def test_scheduler(self):
        self.assertEqual(schedule(None, 1), [1, 2, 3, 4, 5, 6, 0])
        ranking = [0, 0, 0, 0, 10000, 50, 0]
        self.assertEqual(schedule(ranking, 2), [4, 5, 2, 3, 6, 0, 1])
        for c in range(21):
            self.assertEqual(sorted(schedule(ranking, c)), list(range(7)))
        for invalid in ([0] * 6, [1.0] * 7, [True] * 7, [-1] * 7, [10001] * 7):
            with self.assertRaises(ValueError):
                schedule(invalid)
