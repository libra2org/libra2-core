"""Limits drive. One customer pushes the unchanged XXII deployment until the charter aborts.

Every attempt is a real signed order. The expected binding check is computed before the
order from the authenticated state; the native outcome and abort code are recorded after.
"""

import sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "continuity"))
sys.path.insert(0, str(HERE.parent / "stranger"))
import native19
from worker import Firm, record, HOME
from roles import LIMIT, ZERO, serial, witness, check
from channel import save, load


class Driver(Firm):
    def send(self, key, op, *args):
        try:
            w = self.wallet(key)
            check(op in w.permit["ops"])
            q = dict(pin=self.pin, op=op, args=[self.pin, *args], lost=False)
            save("authorized.json", q)
            h, ok = w.submit(q, True)
            x = native19.readproof(Path.cwd(), self.pin, self.c["waypoint"], h, False)
            record("attempt", function=op, hash=h, key=key, success=ok, execution=x["execution"], gas=x["gas"], version=x["version"])
            return h, ok, x
        finally:
            import os
            os.chdir(HOME)

    def expected(self, m, seller, price):
        me = next(p for p in m["people"] if p["id"] == self.id)
        busy = sum(j["supplier"] == seller and j["state"] < 4 for j in m["jobs"])
        if me["open"] >= 2:
            return "CAP:open<2"
        if me["gross"] + price > LIMIT:
            return "CAP:gross<=1000000"
        if busy >= 3:
            return "CAP:busy<3"
        if price > me["credit"]:
            return "MONEY:credit"
        if sum(p["gross"] for p in m["people"]) + price > 3_000_000:
            return "GROUP_CAP"
        if m["reserve"] < 3_200_000 + price // 8:
            return "MONEY:reserve"
        return "ok"

    def attempt(self, lot, supplier, a=30, b=40):
        m = self.state()
        p = next(x for x in m["people"] if x["id"] == self.a[supplier])
        key = self.name + "-" + supplier
        jid = serial(self.pin, self.a[key], lot, ZERO, p["id"])
        want = self.expected(m, p["id"], p["ask"])
        h, ok, x = self.send(key, "order", jid, p["id"], p["ask"], a, b, ZERO, lot)
        row = dict(lot=lot, supplier=supplier, price=p["ask"], expected=want, success=ok, execution=x["execution"], gas=x["gas"],
                   version=x["version"], hash=h, grossBefore=next(q for q in m["people"] if q["id"] == self.id)["gross"], reserve=m["reserve"])
        self.rows.append(row)
        save("limits.json", dict(rows=self.rows))
        return ok, jid

    def settle(self, jid):
        for _ in range(200):
            m = self.state()
            j = next((x for x in m["jobs"] if x["id"] == jid), None)
            if j and j["state"] == 2:
                self.send(self.name, "consume", jid)
                return True
            if j and j["state"] >= 4:
                return True
            time.sleep(0.5)
        return False

    def drive(self):
        self.rows = []
        # Two open orders, then a third: open<2 binds.
        ok1, j1 = self.attempt(0, "forge")
        ok2, j2 = self.attempt(1, "mill")
        self.attempt(2, "forge")
        for j in (j1, j2):
            self.settle(j)
        # Keep buying alternate suppliers until lifetime gross binds.
        lot = 2
        for n in range(6):
            ok, j = self.attempt(lot, ("forge", "mill")[n % 2])
            if not ok:
                break
            self.settle(j)
            lot += 1
            if lot >= 6:
                break
        record("drive", attempts=len(self.rows), bound=[r["expected"] for r in self.rows if not r["success"]])


if __name__ == "__main__":
    check(sys.argv[1] == "drive")
    Driver().drive()
