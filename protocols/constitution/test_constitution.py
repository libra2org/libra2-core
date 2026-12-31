"""Local controls. No live node, credential or archived transaction needed."""

from collections import Counter
import copy
import random
import unittest

from actor import ready
from cases import ACTORS, plan
from ledger import apply, decode, invariants
from costs20 import choices, hhi
from audit20 import check_entry, encode


def fixture():
    return dict(
        addresses={name: f"{i+1:064x}" for i, name in enumerate(ACTORS)},
        until=1800,
        pin="bb" * 32,
    )


class Controls(unittest.TestCase):
    def setUp(self):
        self.config = fixture()
        self.cases = plan(self.config)
        self.a = self.config["addresses"]

    def test_keeper_boundaries(self):
        for order, action, state, threshold in (
            ("third", "timeout", 1, 201),
            ("reinvest", "no-parties", 2, 200),
        ):
            job = dict(
                id="0x" + self.cases[order]["args"][0],
                review="200",
                expires="200",
                state=str(state),
            )
            case = self.cases[action]
            self.assertFalse(ready(case, dict(jobs=[job]), threshold - 1))
            self.assertTrue(ready(case, dict(jobs=[job]), threshold))
            job["state"] = "4"
            self.assertFalse(ready(case, dict(jobs=[job]), threshold + 1))
            with self.assertRaises(ValueError):
                ready(case, dict(jobs=[job, job]), threshold)
            with self.assertRaises(ValueError):
                ready(case, dict(jobs=[]), threshold)

    def test_intent(self):
        q = self.cases["first"]
        v = dict(
            payer=self.a["one"],
            function="order",
            module=self.a["publisher"] + "::lot",
            success=True,
            args=list(map(encode, [self.config["pin"], *q["args"]])),
        )
        check_entry(q, v, self.a, self.config)
        for i in range(len(v["args"])):
            other = copy.deepcopy(v)
            other["args"][i] += "00"
            with self.assertRaises(ValueError):
                check_entry(q, other, self.a, self.config)
        for k in ("payer", "module", "function", "success"):
            with self.assertRaises(ValueError):
                check_entry(q, dict(v, **{k: False}), self.a, self.config)

    def test_abort_location_and_code(self):
        q = self.cases["alias"]
        who = self.a[q["who"]]
        module = self.a["publisher"] + "::lot"
        reason = "MoveAbort { location: " + module + ", code: 1, info: None }"
        v = dict(
            payer=who,
            function=q["fn"],
            module=module,
            success=False,
            execution=reason,
            args=list(map(encode, [self.config["pin"], *q["args"]])),
        )
        check_entry(q, v, self.a, self.config)
        for reason2 in (
            reason.replace("code: 1", "code: 3"),
            reason.replace(module, "foreign"),
            "Success",
        ):
            with self.assertRaises(ValueError):
                check_entry(q, dict(v, execution=reason2), self.a, self.config)

    def test_decoding(self):
        raw = "20" + "bb" * 32 + "11" * 32 + "22" * 32 + "00" * 3 + "00" * 48
        self.assertEqual(decode(raw)["escrow"], 0)
        for other in (
            raw[:-2],
            raw + "00",
            "21" + raw[2:],
            raw[:194] + "0d" + raw[196:],
        ):
            with self.assertRaises(ValueError):
                decode(other)

    def run_trace(self, reverse=False):
        m = None
        ledger = Counter()
        calls = list(self.cases.items())
        i = list(self.cases).index("first")
        if reverse:
            calls[i : i + 2] = reversed(calls[i : i + 2])
        for label, call in calls:
            if call["abort"]:
                continue
            state = {}
            if call["fn"] in ("order", "deliver"):
                state = {"jobs": {call["args"][0]: dict(expires=200, review=155)}}
            m = apply(m, call, self.a[call["who"]], ledger, self.config, state)
            invariants(m)
            if label == "reinvest":
                self.assertEqual(m["people"][self.a["south"]]["credit"], 60000)
                self.assertEqual(m["people"][self.a["buyer"]]["gross"], 1000000)
        return m, ledger

    def test_interleavings_and_conservation(self):
        m, cash = self.run_trace()
        self.assertEqual((m, cash), self.run_trace(True))
        self.assertEqual(
            sum(cash.values()) + m["vault"] + m["reserve"] + m["protected"], 0
        )
        self.assertEqual(m["escrow"], 0)
        for key in ("fees", "protected", "reserve", "bonds", "escrow", "vault"):
            with self.assertRaises(ValueError):
                invariants(dict(m, **{key: m[key] + 1}))
        for sub, ident, fields in (
            ("people", "buyer", ["credit", "gross", "open"]),
            ("grants", "five", ["used", "generation"]),
        ):
            for field in fields:
                other = copy.deepcopy(m)
                other[sub][self.a[ident]][field] += 1
                with self.assertRaises(ValueError):
                    invariants(other)

    def test_concentration(self):
        self.assertIsNone(hhi({}))
        self.assertEqual(hhi(dict(north=1, south=1)), 0.5)
        self.assertEqual(hhi(dict(north=1, south=1), True), 1)
        self.assertEqual(hhi(dict(north=1, outside=1), True), 0.5)

    def test_repricing_no_imputation(self):
        rows = [
            dict(quote={}, period=0, ceiling=900000),
            dict(quote={"s": 200000}, period=1, ceiling=200000),
        ]
        self.assertEqual(choices(rows, 10000), [(1, "s", 200000)])
        self.assertEqual(choices(rows, 40000), [])
        self.assertEqual(choices(rows, 40000, False), [(1, "s", 200000)])
        self.assertEqual(choices(rows, 10000, budget=199999), [])

    def test_demand_monotonic_at_fixed_net(self):
        rng = random.Random(3200)
        for _ in range(200):
            rows = [
                dict(
                    period=t,
                    ceiling=rng.randrange(190000, 500001),
                    quote={
                        s: rng.randrange(120000, 450001)
                        for s in ("a", "b", "c")
                        if rng.randrange(3)
                    },
                )
                for t in range(12)
            ]
            prior = set(range(12))
            for fee in (0, 10000, 30000, 40000, 100000, 500000):
                accepted = {p for p, _, _ in choices(rows, fee)}
                self.assertLessEqual(accepted, prior)
                prior = accepted


if __name__ == "__main__":
    unittest.main(verbosity=2)
