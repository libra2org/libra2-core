"""Small fixed fixtures only. Never access campaign seeds or held-out outcomes."""

import unittest

import policies as p
import science as s


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.jobs = [
            dict(id=str(k), value=27, offers={"C": [1, 9], "D": [1, 8], "E": [1, 7]})
            for k in range(4)
        ]
        self.cap = dict(C=2, D=2, E=2)

    def choose(self, a, h=(), **kw):
        return p.plan(a, self.jobs, h, self.cap, 4, **kw)["assignment"]

    def test_exchange(self):
        initial = self.choose("E")
        for j in self.jobs:
            j["signal"] = {"E": 0.92}
        final = self.choose("E", prior=initial)
        self.assertNotEqual(final, initial)
        self.assertEqual(p.covered(initial), p.covered(final))
        self.assertNotIn("E", final.values())
        for rejection in ("refused", "expired", "ok"):
            frame = {
                "latent": {
                    j["id"]: {"consent": dict.fromkeys(p.SUPPLIERS, rejection)}
                    for j in self.jobs
                }
            }
            charges, result = s.negotiate(frame, initial, final)
            self.assertEqual(result, final if rejection == "ok" else initial)
            self.assertGreater(charges["exchange_cost"], 0)

    def test_authority(self):
        bad = [{"0": "C"}, dict.fromkeys("0123", "C"), dict.fromkeys("0123", "P")]
        for choice in bad:
            with self.assertRaises(ValueError):
                p.verify(self.jobs, self.cap, 4, choice)
        fixed = self.choose("B")
        with self.assertRaises(ValueError):
            p.verify(self.jobs, self.cap, 3, fixed)
        with self.assertRaises(ValueError):
            self.choose("E", prior={**fixed, "0": ""})
        with self.assertRaises(ValueError):
            self.choose("H")
        with self.assertRaises(ValueError):
            self.choose("D", prior=fixed)
        with self.assertRaises(ValueError):
            self.choose("D", [(False, "C", False)])

    def test_learning(self):
        missing = [[True, "E", None], [False, "E", None]]
        self.assertEqual(p.posterior(missing, "E"), p.posterior([], "E"))
        history = [[True, "E", False]] * 5
        self.assertNotIn("E", self.choose("D", history).values())
        reset = p.posterior(history + [[True, "E", True]] * 2, "E")
        self.assertTrue(reset["reset"])
        self.assertEqual(reset["support"], 7)
        self.assertLess(reset["weight"], 2)

    def test_bounded_coverage(self):
        for seed in ("x", "y", "z"):
            for release in s.world(seed, "scarce"):
                kw = {k: release[k] for k in ("jobs", "capacity", "draw", "budget")}
                choices = {a: p.plan(a, history=[], **kw) for a in "BCDE"}
                for result in choices.values():
                    self.assertEqual(
                        p.covered(result["assignment"]),
                        p.covered(choices["B"]["assignment"]),
                    )
                    self.assertGreater(result["probability"], 0)

    def test_evidence_and_deadline(self):
        job = self.jobs[0]
        state = dict(
            receipt=dict(B=10, C=0),
            restart=0,
            lost=True,
            failed=dict(C=False),
            deadline=4,
        )
        label, counts = s.outcome(job, "C", state)
        self.assertEqual(label, [None, "C", None])
        self.assertFalse(counts["called"])
        self.assertGreater(counts["unresolved"], 0)
        state.update(receipt=dict(B=0, C=10))
        label, counts = s.outcome(job, "C", state)
        self.assertEqual(label, [True, "C", None])
        self.assertTrue(counts["called"])
        self.assertEqual(counts["rescued"], 0)
        state.update(receipt=dict(B=0, C=0), deadline=1)
        _, counts = s.outcome(job, "C", state)
        self.assertEqual(counts["called"], 0)
        state.update(deadline=2)
        label, counts = s.outcome(job, "C", state)
        self.assertEqual(label, [True, "C", True])
        self.assertEqual(counts["on_time"], 1)
        self.assertEqual(counts["unresolved"], 0)
        # 27 - 2 - 5 - 1 - 9, seven messages, settlement, capital and recovery.
        self.assertEqual(counts["net"], 1000 - 14 - 28 - 38 - 5)

    def test_blindness_and_oracle(self):
        def audited(**request):
            self.assertLessEqual(
                set(request),
                {"arm", "history", "jobs", "draw", "budget", "capacity", "prior"},
            )
            self.assertLessEqual(len(request["history"]), 27)
            for j in request["jobs"]:
                self.assertEqual(
                    set(j),
                    {"id", "value", "offers"}
                    | ({"signal"} if "prior" in request else set()),
                )
            return p.plan(**request)

        with s.live_process() as ask:
            for case in s.CASES:
                row = s.evaluate("fixture", case, audited)
                self.assertEqual(
                    s.encode(row), s.encode(s.evaluate("fixture", case, ask))
                )
                for a, metrics in row["counts"].items():
                    self.assertLessEqual(metrics["net"], row["counts"]["H"]["net"])
                    self.assertEqual(metrics["on_time"] + metrics["unfinished"], 30)
                    if a in "CDE":
                        self.assertEqual(
                            metrics["reserved"], row["counts"]["B"]["reserved"]
                        )
                if case == "blackout":
                    self.assertEqual(row["counts"]["B"]["rescued"], 0)
                    self.assertEqual(
                        row["counts"]["B"]["on_time"], row["counts"]["A"]["on_time"]
                    )

    def test_statistics(self):
        self.assertEqual(s.FAMILY, 48)
        self.assertGreater(s.power(2, "net_per_demand"), 150)
        self.assertAlmostEqual(s.interval(2, 0)["lower"], 2)


def audit():
    """Reprice recorded assignments without the live policy or evaluator scorer."""
    from collections import Counter
    from itertools import product
    import gzip
    import json

    def check(test):
        if not test:
            raise ValueError(
                f"failed independent accounting in world {world}, window {w}"
            )

    def terms(job, slot, facts):
        fee, strike = job["offers"].get(slot, [0, 0])
        first = 1 + facts["receipt"]["B"] + facts["restart"]
        end = facts["deadline"]
        asked = int(facts["lost"] and first < end and slot != "")
        finish = first + (1 + facts["receipt"][slot] if asked else 0)
        late = finish > end
        saved = asked if not late and asked and not facts["failed"][slot] else 0
        valid = int(not late and (not facts["lost"] or saved > 0))
        locked = 7 + (fee + strike + 2 if slot else 0)
        messages = 3 + 2 * int(bool(slot)) + 2 * asked
        return Counter(
            gross=valid * 100 * job["value"],
            attempt=-700,
            waste=-400 * (1 - valid - int(late)),
            exercise=-100 * saved * strike,
            fees=-100 * fee,
            messages=-2 * messages,
            settlement=-10 - 8 * int(bool(slot)) - 10 * asked,
            capital=-min(finish, end) * locked,
            recovery=-5 * (asked + facts["restart"]),
        )

    def validate(a):
        if set(a) != set(ids) or any(
            list(a.values()).count(supplier) > n
            for supplier, n in frame["capacity"].items()
        ):
            return False
        return (
            all(a[k] in values[k] for k in ids)
            and sum(offers[k][a[k]][0] for k in ids if a[k]) <= frame["budget"]
        )

    totals = {arm: Counter() for arm in s.ARMS}
    report = json.loads(s.COMPARISON.read_text())
    world = w = 0
    equal = distinct = 0
    checked = set()
    with gzip.open(s.ARCHIVE) as archive:
        for world, line in enumerate(archive, 1):
            row = json.loads(line)
            check(row["seed"] not in checked)
            checked.add(row["seed"])
            amounts = {a: Counter() for a in s.ARMS}
            for w, frame in enumerate(s.world(row["seed"], row["case"])):
                offers = {j["id"]: j["offers"] for j in frame["jobs"]}
                ids = list(offers)
                values = {
                    j["id"]: {
                        slot: terms(j, slot, frame["latent"][j["id"]])
                        for slot in ["", *j["offers"]]
                    }
                    for j in frame["jobs"]
                }
                inquiry = 4 * sum(map(len, offers.values()))
                decisions = {a: entries[w] for a, entries in row["decisions"].items()}
                required = {k for k, v in decisions["B"]["initial"].items() if v}
                if decisions["B"]["initial"] == decisions["C"]["initial"]:
                    equal += 1
                else:
                    distinct += 1
                best = None
                for choice in product(*(values[k] for k in ids)):
                    if validate(dict(zip(ids, choice))):
                        reward = sum(
                            sum(values[k][v].values()) for k, v in zip(ids, choice)
                        )
                        reward -= inquiry if any(choice) else 0
                        best = reward if best is None else max(best, reward)
                for arm, entry in decisions.items():
                    final = entry["final"]
                    initial = entry.get("initial", final)
                    proposed = entry.get("proposed") or initial
                    for choice in (initial, proposed, final):
                        check(validate(choice))
                        if arm in "CDE":
                            check({k for k, v in choice.items() if v} == required)
                    legs = [k for k in ids if initial[k] != proposed[k]]
                    if legs:
                        check(arm in "EG")
                        check(all(initial[k] and proposed[k] for k in legs))
                    valid = all(
                        frame["latent"][k]["consent"][v] == "ok"
                        for k in legs
                        for v in (initial[k], proposed[k])
                    )
                    check(final == (proposed if valid else initial))
                    money = Counter()
                    for k, v in final.items():
                        money.update(values[k][v])
                    if arm != "A" and (arm != "H" or any(final.values())):
                        money["messages"] -= inquiry
                    if legs:
                        money["exchange"] -= 12 + 24 * len(legs)
                        money["messages"] -= 2 * (2 + len(legs) * 4)
                    check(sum(money.values()) <= best)
                    if arm == "H":
                        check(sum(money.values()) == best)
                    amounts[arm].update(money)
            for arm, money in amounts.items():
                check(sum(money.values()) == row["counts"][arm]["net"])
                totals[arm].update(money)
    check(world == report["worlds"])
    for arm, money in totals.items():
        check(sum(money.values()) == report["cases"]["all"][arm]["counts"]["net"])
    return dict(
        worlds=world,
        assignments=world * 30 * len(totals),
        fixed_and_cost_identical_windows=equal,
        fixed_and_cost_different_windows=distinct,
        units="hundredths",
        decomposed=totals,
    )


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--audit"]:
        import json

        print(json.dumps(audit(), indent=2))
    else:
        unittest.main()
