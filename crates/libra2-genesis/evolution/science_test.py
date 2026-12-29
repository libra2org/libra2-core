"""Gen IX economic tests on separate development fixtures."""

import unittest
from copy import deepcopy
from science_stats import FRACTION, CASES, ARMS, DEFAULT, EQUAL, world, scenario, audit
from science_router import check
from science_search import population, restore
from science_review import attest, import_view
from science_intelligence import parse


class Research(unittest.TestCase):
    def test_design(self):
        self.assertEqual(len(set(FRACTION)), 32)
        for k in range(1, 256):
            sub = [i for i in range(8) if k >> i & 1]
            if len(sub) <= 3:
                self.assertEqual(
                    sum((-1) ** sum(x[i] for i in sub) for x in FRACTION), 0
                )

    def test_authority(self):
        for field, value in (
            ("validator", 1),
            ("risk", 900),
            ("wait", True),
            ("treasury", 1),
            ("memory", 8),
        ):
            with self.assertRaises(ValueError):
                check({**DEFAULT, field: value})
        reg = dict(population=population("development"))
        self.assertEqual(restore(reg, reg["population"][2])["id"], "s00")

    def test_receipt(self):
        rows = world("pooling", 53)
        m, e, c = scenario(rows, "I", DEFAULT, EQUAL, True)
        history = audit(rows, m, e, c, "I", ARMS["I"], EQUAL)
        proof = attest(history, "auditor", "public", 8)
        import_view(proof, proof, "public", 8)
        for k, v in (
            ("permissions", ["sign"]),
            ("source", "planner"),
            ("scope", "all"),
        ):
            with self.assertRaises(ValueError):
                import_view({**proof, k: v}, proof, "public", 8)
        with self.assertRaises(ValueError):
            import_view(proof, proof, "public", 9)
        edits = deepcopy(e)
        edits[0]["after"][0] -= 1
        edits[0]["after"][1] += 1
        with self.assertRaises(ValueError):
            audit(rows, m, edits, c, "I", ARMS["I"], EQUAL)

    def test_isolation(self):
        for case in CASES:
            rows = world(case, 11)
            changed = [(x, (0, 0), 10) for x, y, t in rows]
            pick = lambda d: scenario(d, "I", DEFAULT, EQUAL, True)[1][0]["choice"]
            self.assertEqual(pick(rows), pick(changed))

    def test_model(self):
        for value in (
            '{"route":"pool","permission":true}',
            '{"route":"approve"}',
            "true",
            "free text",
        ):
            self.assertEqual(parse(value), "abstain")

    def test_accounts(self):
        for case in CASES:
            for arm in ARMS:
                rows = world(case, 16)
                m, e, c = scenario(rows, arm, DEFAULT, EQUAL, True)
                audit(rows, m, e, c, arm, ARMS[arm], EQUAL)


if __name__ == "__main__":
    unittest.main()
