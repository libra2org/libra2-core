"""Small-state exposure model plus negative checks over the real conversation."""

import copy, unittest
from report import R, json, check_order, work, operators
from planner import choose, recommend
from nacl.exceptions import BadSignatureError


class Controls(unittest.TestCase):
    def test_rest_address(self):
        from native import address

        for width in range(1, 65):
            self.assertEqual(address("0x" + "1".rjust(width, "0")), "0" * 63 + "1")
        for invalid in ("0x", "1", "0x00 00", "0x" + "1" * 65, 1, "0x-2", "0xgg"):
            with self.assertRaises(ValueError):
                address(invalid)

    def test_budget(self):
        # A budget of 10, two individually affordable proposals of 6 and 7.
        # Unknown, approved and settled all count against the same ceiling.
        states = {(0, 0, 1, True)}
        while True:
            nxt = set(states)
            for a, b, g, live in states:
                held = 6 * bool(a) + 7 * bool(b)
                self.assertLessEqual(held, 10)
                nxt.add((a, b, 2, False))
                nxt.add((a, b, g, False))
                for slot, price in enumerate([6, 7]):
                    stage = (a, b)[slot]
                    moves = []
                    if not stage and live and price + held <= 10:
                        moves = [1]
                    if stage == 1:
                        moves = [2, 3]
                    if stage == 2:
                        moves = [3]
                    if stage == 3:
                        moves = [4]
                    for value in moves:
                        pair = [a, b]
                        pair[slot] = value
                        nxt.add((*pair, g, live))
            if states == nxt:
                break
            states = nxt
        self.assertEqual(len(states), 27)

    def test_advice(self):
        bids = [dict(price=9), dict(price=8)]
        for p in (None, {}, True, dict(choice=False), dict(choice=4), dict(choice=1, sign=True)):
            row = dict(
                price=[9, 8],
                limit=10,
                latency=[4, 6],
                deadline=8,
                online=[True, True],
                verified=[True, True],
            )
            self.assertFalse(choose(row, p)["valid"])

        def fail(_):
            raise TimeoutError()

        self.assertEqual(recommend(bids, fail)["choice"], 2)

    def test_material(self):
        for bins in ([[1, 5]], [[4], [1]], [[1, 3], [3, 1]], [[4], [2]]):
            self.assertFalse(work("check", dict(pieces=[1, 3], width=4, bins=bins)))

    def test_retry_binding(self):
        from report import check_recovery

        order = dict(conversation=dict(gateway="rust"), recovered_by="python", reader=2)
        sale = dict(
            module="org",
            function="pay",
            sender="bob",
            args=[1],
            sequence=0,
            version=9,
            success=True,
        )
        retry = dict(sale, success=False, sequence=1, version=14)
        check_recovery(order, 1, sale, retry)
        for changed in [
            None,
            sale,
            dict(retry, success=True),
            dict(retry, args=[2]),
            dict(retry, sender="eve"),
            dict(retry, sequence=2),
            dict(retry, version=8),
        ]:
            with self.assertRaises(ValueError):
                check_recovery(order, 1, sale, changed)
        for changed in [dict(order, reader=1), dict(order, recovered_by="rust")]:
            with self.assertRaises(ValueError):
                check_recovery(changed, 1, sale, retry)

    def test_replay(self):
        if not (R / "cooperative").exists():
            self.skipTest("Run v120-org to obtain signed transactions")
        folder = R / (R / "cooperative").read_text().strip()

        def get(n):
            return json.loads((folder / (n + ".json")).read_bytes())

        order = get("orders")[1]
        tx = next(t for t in get("verified-users") if t["hash"] == order["tx"])
        pin = get("pin")
        org = get("outcome")["organization"]
        check_order(order, pin, org, tx)
        for path, v in [
            (("amount",), 0),
            (("terms", "generation"), 1),
            (("bins",), []),
            (("conversation", "steps", 6, 4), "00" * 64),
            (("conversation", "steps", 1, 1), "00" * 64),
            (("conversation", "grant", 1), "0" * 64),
            (("conversation", "steps"), []),
        ]:
            changed = copy.deepcopy(order)
            item = changed
            for key in path[:-1]:
                item = item[key]
            item[path[-1]] = v
            with self.assertRaises((ValueError, BadSignatureError)):
                check_order(changed, pin, org, tx)
        for k, v in [("hash", "00"), ("sender", "00"), ("success", False), ("args", [])]:
            with self.assertRaises(ValueError):
                check_order(order, pin, org, dict(tx, **{k: v}))
        data = get("operators")
        data["packet"]["threshold"] = 4
        with self.assertRaises(ValueError):
            operators(data, get("deployment")["anchor"])


if __name__ == "__main__":
    unittest.main()
