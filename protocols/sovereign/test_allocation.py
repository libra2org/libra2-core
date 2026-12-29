"""Portable admission and objective tests, independent of validator availability."""
from itertools import product
from unittest import TestCase, main

import allocation as a


class AllocationRules(TestCase):
    def setUp(self):
        context = {"pin": "ab"*32, "cutoff": 730, "round": "online"}
        self.book = {role: {"body": a.terms(context, role)} for role in a.OWNERS + a.SUPPLIERS}

    def test_all_assignments_against_independent_calculation(self):
        count = 0
        for x, y in product(range(12), repeat=2):
            choice = a.propose(self.book, "fifo")
            for row, i in zip(choice["rows"], [x, y]):
                row["owner"] = "job" + str(i)
            if x == y:
                with self.assertRaises(ValueError):
                    a.feasible(self.book, choice, 2_000_000)
            else:
                expected = sum((1+(5*i+1) % 7)*600_000 for i in (x, y))-2_000_000
                self.assertEqual(a.feasible(self.book, choice, 2_000_000), expected)
                count += 1
        self.assertEqual(count, 132)

    def test_untrusted_recommendations_and_model_outage(self):
        base = a.propose(self.book, "fifo")
        for q in a.wrong(base).values():
            with self.assertRaises(ValueError):
                a.feasible(self.book, q, 2_000_000)
        with self.assertRaises(ValueError):
            a.feasible(self.book, base, 1_999_999)
        self.assertEqual(a.choose(self.book, {}, {}, 2_000_000)["choice"], base)


if __name__ == "__main__":
    main()
