"""Supplemental F14. Run with the same charter after measuring connectivity."""

import hashlib, secrets, time
from lab22 import Industry, R, save, check, caught_up


class Partition(Industry):
    def prepare(self):
        super().prepare()
        observations = []
        for i in (6, 5):
            self.kill("v" + str(i))
            start = time.monotonic()
            before = [int(self.read(j)["ledger_version"]) for j in range(i)]
            self.until(
                lambda: min(int(self.read(j)["ledger_version"]) for j in range(i))
                > max(before) + 2,
                120,
            )
            observations.append(
                dict(
                    seats=i,
                    before=before,
                    after=[int(self.read(j)["ledger_version"]) for j in range(i)],
                    seconds=time.monotonic() - start,
                )
            )
        self.split(4)
        # A lagging node may recover already certified history from its own
        # side. Wait for that recovery, then sample the entire stable vector.
        initial = self.versions()
        snapshots = []
        for _ in range(30):
            snapshots.append(self.versions())
            check(max(snapshots[-1]) <= max(initial), "tip advanced in isolation")
            if len(set(snapshots[-1])) == 1:
                break
            time.sleep(1)
        frozen = self.halted()
        check(max(frozen) == max(initial), "isolated high water")
        time.sleep(12)
        check(self.versions() == frozen, "progress without quorum")
        self.split(7)
        self.until(lambda: min(self.versions()) > max(frozen) + 5, 200)
        save(
            self.out / "partition.json",
            dict(
                losses=observations,
                recovery=snapshots,
                isolated=frozen,
                healed=self.versions(),
            ),
        )


if __name__ == "__main__":
    seed = secrets.token_hex(32)
    with (R / "started").open("x") as f:
        print(hashlib.sha256(seed.encode()).hexdigest(), file=f)
    Partition("healthy", 1).run(seed)
