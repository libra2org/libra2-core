"""Development fixtures isolated from pilot and measured worlds."""

import unittest
from copy import deepcopy
import science
from science_cash import trace, OPEN
from science_engine import market, run, CASES, upper, CELLS
from science_replay import audit, append, memory, projection
from science_plan import Outcome, Risk, propose, validate, admission


class TestEnterprise(unittest.TestCase):
    def test_postings(self):
        p = trace(
            [
                "reserve",
                "failed",
                "refuse",
                "transfer",
                "late",
                "deliver",
                "interrupt",
                "settle",
            ]
        )
        self.assertEqual(p[-1], [[168, 32, 15, 21, 11, 17, 17, 19], 0])
        self.assertEqual(p[0], p[1])
        self.assertEqual(p[4], p[6])
        for op in ("cancel", "expire"):
            self.assertEqual(
                trace(["reserve", op])[-1], [[180, 32, 15, 15, 11, 16, 16, 15], 0]
            )
        for ops in (
            ["reserve", "transfer", "transfer"],
            ["reserve", "deliver", "cancel"],
            ["reserve", "settle"],
            ["reserve", "deliver", "settle", "settle"],
        ):
            with self.assertRaises(ValueError):
                trace(ops)
        with self.assertRaises(ValueError):
            trace(["reserve"], fee=10)

    def test_worlds(self):
        for c in CASES:
            m = market(c, 3408)
            ceiling = upper(m)["net"]
            for arm in CELLS:
                summary, t, details = run(arm, m, True)
                self.assertGreaterEqual(ceiling, summary["net"])
                audit(t, summary, m)
                memory(details, m, arm)

    def test_proposals(self):
        p = propose(9, (0.8, 0.7), 6, 1500, True)
        validate(p, 9, 6, 1500, True)
        for bad in (
            p._replace(benefit=9999),
            p._replace(action="upgrade"),
            p._replace(authority=("planner",)),
            p._replace(revision=8),
            p._replace(expires=11),
            p._replace(probability=(0.8, float("nan"))),
        ):
            with self.assertRaises(ValueError):
                validate(bad, 9, 6, 1500, True)

    def test_memory(self):
        first = Outcome(0, 2, 1)
        a = append([], first, first)
        correction = Outcome(0, 2, 0)
        with self.assertRaises(ValueError):
            append(a, correction, first, 0)
        b = append(a, correction, correction, 0)
        self.assertEqual(projection(b), [correction])
        self.assertEqual(projection(a), [first])
        self.assertEqual(a, b[:1])
        altered = deepcopy(b)
        altered[0][2] = correction
        with self.assertRaises(ValueError):
            projection(altered)
        for bad in (
            "new charter",
            Outcome(0, 5, 1),
            Outcome(0, 2, True),
            Outcome(1, 2, 3),
        ):
            with self.assertRaises(ValueError):
                append(a, bad, bad)
        book = Risk()
        book.ingest(first)
        with self.assertRaises(ValueError):
            book.ingest(first)

    def test_corrupt_balanced_tape(self):
        inputs = market("stable", 80)
        summary, p, _ = run("E", inputs)
        for index in range(len(p)):
            row = list(p[index])
            row[6] -= 1
            row[7] += 1
            with self.assertRaises(ValueError):
                audit(p[:index] + [row] + p[index + 1 :], summary, inputs)

    def test_alternatives(self):
        for policy in ("cheap", "expected", "robust"):
            self.assertIsNone(admission(2, 10, 7, 9, 250, 0.19, policy)[1])
            self.assertIsNotNone(admission(16, 12, 6, 196, 250, 0.03, policy)[1])

    def test_summary(self):
        sample = {
            case: [science.trial(case, k, "development")["metrics"] for k in range(3)]
            for case in CASES
        }
        science.compare(sample, dict(factors="abcd", power={"powered": False}), {})


if __name__ == "__main__":
    unittest.main()
