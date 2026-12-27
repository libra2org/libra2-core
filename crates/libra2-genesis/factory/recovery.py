"""The buyer can seek replacement only after authenticated expiry."""

from guarded import Guarded, digest, put, read, sys, time
from wire import wait


class Restartable(Guarded):
    def expire(self):
        if self.id != self.conf.get("keeper", 0):
            return
        for marker in list(self.mail.glob("open-*"))[:96]:
            rev, end, op = read(marker)
            if (self.mail / f"ended-{rev}").exists() or time.time_ns() // 1000 < end:
                continue
            b = self.watch(rev)
            if not b["active"] or digest("quote", b["active"]) != op:
                # The keeper may have stopped between finality and acknowledgment.
                # Republish only a wakeup hint. The buyer still authenticates closure.
                if b["rev"] > rev:
                    put(self.mail / f"ended-{rev}", True)
                continue
            # Never sign against a frozen head. Wait for certified ledger time to advance.
            if self.now < end:
                continue
            first = self.now

            def advancing():
                self.watch(rev)
                return self.now > first + 500000

            wait(advancing, 80)
            if self.book["active"] and digest("quote", self.book["active"]) == op:
                result = self.broadcast({"Expire": op})
                self.watch(result)
            put(self.mail / f"ended-{rev}", True)

    def purchase(self, goal):
        k = digest("task", goal["task"])
        if any(
            x["task_id"] == k and x["action"] == "refund"
            for x in self.state["results"].values()
        ):
            self.watch()
            if self.book["active"] is not None or k in self.book["paid"]:
                return
            self.state["plans"].pop(k, None)
        return super().purchase(goal)


if __name__ == "__main__":
    Restartable(sys.argv[1]).main()
