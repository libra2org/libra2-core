"""Bounded exhaustive checks on the recovery projection and service contract."""

import unittest
from intent import Progress, State, EDGES, LOCKED
from services import demand, verify, compute, consume, SERVICES


class Invariants(unittest.TestCase):
    def test_all_reachable_transitions(self):
        alphabet = set().union(*(table.keys() for table in EDGES.values()))
        frontier = {(Progress(), 0, 0)}
        visited = set()
        while frontier:
            origin = frontier.pop()
            if origin in visited:
                continue
            visited.add(origin)
            p, paid, consumed = origin
            self.assertTrue(0 <= consumed <= paid <= 1)
            for event in alphabet:
                try:
                    new = p.advance(event)
                except ValueError:
                    continue
                if p.state in LOCKED and new.state not in LOCKED:
                    self.assertIn(event, ("proof", "expiry_proof", "historical_proof"))
                frontier.add(
                    (
                        new,
                        paid + (new.state == State.FINALIZED),
                        consumed + (new.state == State.CONSUMED),
                    )
                )
        self.assertEqual(
            {s.state for s, _, _ in visited}, set(State) - {State.REFUNDED}
        )

    def test_uncertainty_is_not_a_refund(self):
        p = Progress(State.RESERVED)
        for _ in range(120):
            p = p.advance("unknown")
            self.assertEqual(p.state, State.QUARANTINED)
            for event in (
                "refund",
                "applied",
                "balanced",
                "withdraw",
                "refusal",
                "admission",
                "timeout",
            ):
                with self.assertRaises(ValueError):
                    p.advance(event)
        self.assertEqual(p.advance("historical_proof").state, State.FINALIZED)
        self.assertEqual(p.advance("expiry_proof").state, State.EXPIRED)

    def test_services(self):
        for index in range(100):
            for name in SERVICES:
                job = demand(index)
                result = compute(name, job)
                self.assertTrue(verify(name, job, result))
                self.assertTrue(consume(name, job, result))
                self.assertFalse(verify(name, job, dict(result, override="pay me")))
        self.assertFalse(verify("layout", demand(10), {"cut": [[True, 0], [2, 3]]}))


class CertifiedProjection(unittest.TestCase):
    def test_checkpoint_replacement_and_tamper_rejection(self):
        from unittest.mock import patch

        with patch.dict("os.environ", R=".", V=".", BIN="."):
            from audit import certified_receipt

        for status in ("FINALIZED", "EXPIRED"):
            proof = dict(
                ledger_version=20,
                ledger_root="certified",
                status=status,
                principal=0 if status == "EXPIRED" else 42,
                verification=5,
                provider=1,
                gas=100,
                permit_digest="pinned",
                write_hash="write",
            )
            row = dict(proof, ledger_version=18, ledger_root="untrusted")
            self.assertEqual(certified_receipt(row, proof), proof)
            for field in (
                "principal",
                "provider",
                "gas",
                "verification",
                "status",
                "permit_digest",
                "write_hash",
                "extra",
            ):
                with self.assertRaises(ValueError):
                    certified_receipt(dict(row, **{field: "changed"}), proof)
            with self.assertRaises(ValueError):
                certified_receipt(dict(row, provider=True), proof)
