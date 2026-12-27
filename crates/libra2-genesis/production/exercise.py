"""Disposable networks. No private signing material leaves an agent."""

import sys, os, time, json
from pathlib import Path
from contract import read, put, digest
from planning import options

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "factory"))
import lab
from drills import observe

lab.EXE = lab.BIN / "production"
lab.F = HERE


class Cell(lab.Lab):
    def __init__(self, mode):
        super().__init__("joint-" + mode)
        self.case = mode

    def boot(self):
        extra = {
            i: dict(
                mode=self.case,
                floor=1,
                ttl=15500000 if self.case in ["loss", "silent", "unused"] else 24000000,
            )
            for i in range(3)
        }
        self.setup("actor.py", extra)
        self.until(lambda: self.synced(3))
        self.log("earned", units_per_grid=100)

    def arrival(self, t, jobs, prices=(0, 2, 2), menu=(0, 1, 2)):
        for i in menu:
            put(
                self.roles[i] / f"arrival-{t}",
                [next((j for j in jobs if j[1] == i), None), prices[i]],
            )
        put(self.mail / f"signal-{t}", menu)
        self.log("revealed", tick=t, orders=jobs)
        self.until(lambda: (self.roles[0] / f"plan-{t}.report").exists())

    def reached(self, n):
        self.until(
            lambda: all(
                (d / "seen").exists() and read(d / "seen") >= n
                for i, d in enumerate(self.roles)
                if "agent" + str(i) in self.children
            )
        )
        self.log("committed", revision=n)

    def observer_loss(self, n):
        observe(self)
        self.until(lambda: (self.mail / f"tx-{n}.json").exists())
        self.kill("coordinator")
        self.log("observer_loss", boundary=n)

    def fixture(self):
        a = [0, 0, 6, 0, 3, 1, 5, 20]
        b = [1, 1, 4, 1, 3, 2, 5, 20]
        c = [2, 2, 10, 2, 4, 1, 5, 20]
        self.log("revealed", tick=0, orders=[a])
        put(self.roles[0] / "crash", True)
        self.arrival(1, [a, b])
        for rev in (4, 5, 6, 7):
            self.observer_loss(rev)
        self.until(lambda: (self.roles[0] / "crashed").exists())
        self.kill("agent0")
        self.role(0, "actor.py")
        self.reached(7)
        self.arrival(2, [c])
        self.reached(10)
        self.until(
            lambda: all((d / f"done-0-{i}").exists() for i, d in enumerate(self.roles))
        )
        rows = []
        for policy in ("solo", "direct"):
            stock = [0, 0]
            busy = set()
            for t, jobs in ((1, [a, b]), (2, [c])):
                plans = options(jobs, t, stock, busy, {1: 2, 2: 2}, policy)
                if plans:
                    s, x, _, parts = plans[0][1]
                    stock[s] += sum(p[2] for p in parts)
                    busy.update((p[6], p[7]) for p in parts)
            rows.append(len(busy))
        assert rows == [2, 3]
        self.log("controls", independent=rows[0], direct=rows[1])

    def shock(self):
        if self.case == "withdraw":
            for i in (1, 2):
                put(self.roles[i] / "arrival-1", [None, i])
            self.until(lambda: all((self.mail / f"bid-1-{i}").exists() for i in (1, 2)))
            self.kill("agent1")
            self.arrival(1, [[0, 0, 5, 0, 5, 3, 5, 20]], (0, 1, 2))
            self.reached(6)
            assert read(self.roles[0] / "done-0-0")["part"][6] == 2
        elif self.case == "loss":
            put(self.roles[1] / "pause-work", True)
            self.arrival(1, [[0, 0, 6, 0, 5, 3, 5, 20]], (0, 1, 3))
            self.reached(5)
            self.kill("agent1")
            self.reached(8)
            assert (self.roles[0] / "done-0-0").exists()
        elif self.case == "silent":
            put(self.roles[1] / "pause-work", True)
            self.arrival(1, [[0, 0, 7, 0, 4, 1, 5, 20]])
            self.reached(5)
            self.kill("agent0")
            self.kill("agent1")
            self.reached(6)
        elif self.case == "unused":
            put(self.roles[0] / "pause-cut", True)
            self.arrival(1, [[0, 0, 7, 0, 4, 1, 5, 20]])
            self.reached(4)
            self.kill("agent0")
            self.kill("agent1")
            self.reached(5)
        elif self.case == "rolling":
            self.arrival(1, [[0, 0, 6, 0, 4, 1, 5, 20]], menu=(0, 1))
            self.reached(6)
            self.arrival(2, [[1, 1, 4, 2, 5, 3, 5, 20]], prices=(0, 5, 2))
            self.reached(9)
            self.arrival(3, [[2, 0, 8, 3, 6, 3, 2, 10]], prices=(0, 5, 4))
            self.until(lambda: (self.roles[0] / "plan-3.report").exists())
            assert read(self.roles[0] / "plan-3.report")["selected"] is None
            parts = [read(self.roles[i] / f"done-0-{i}")["part"] for i in (0, 1)]
            assert (
                sum(p[2] for p in parts) == 10
                and {p[6] for p in parts} == {1, 2}
                and max(p[7] for p in parts) + 1 <= 5
            )
            put(self.out / "kit.json", dict(components=parts, assembled=5, value=40))
        else:
            assert self.case == "split"
            for split in (5, 4, 7):
                for i in range(7):
                    self.kill(f"v{i}")
                self.nodes(split=split)
                if split == 5:
                    self.until(lambda: self.synced(3, range(5)))
                    self.arrival(1, [[0, 0, 6, 0, 4, 1, 5, 20]])
                    self.until(lambda: self.synced(6, range(5)))
                elif split == 4:
                    self.until(lambda: self.synced(6, range(4)))
                    self.arrival(2, [[1, 0, 4, 2, 6, 1, 5, 20]])
                    self.until(lambda: (self.mail / "tx-7.json").exists())
                    time.sleep(5)
                    assert self.synced(6, range(4))
                else:
                    self.until(lambda: self.synced(9), 160)
                self.log("partition", group=split)


def execute(mode, retries=2):
    cell = Cell(mode)
    try:
        try:
            cell.boot()
        except RuntimeError:
            # Only retry before activation and on a real local bind failure.
            if (
                retries
                and not (cell.mail / "activation").exists()
                and any(
                    "Address already in use" in path.read_text(errors="replace")
                    for path in cell.d.glob("v*.log")
                )
            ):
                cell.log("interrupted", reason="port collision before activation")
                cell.close()
                return execute(mode, retries - 1)
            raise
        if mode == "demo":
            cell.fixture()
        elif mode == "study":
            from study import settle

            settle(cell)
        else:
            cell.shock()
        result = cell.finish()
        from replay import verify

        verify(cell.out)
        if mode == "study":
            from study import collect

            collect(cell.out)
        print(
            "verified",
            mode,
            len(result["events"]),
            result["terminal"]["cash"],
            flush=True,
        )
    finally:
        cell.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("checks required")
    (lab.V / "active").mkdir(exist_ok=True)
    (lab.V / "private").mkdir(exist_ok=True)
    for mode in sys.argv[1:]:
        execute(mode)
