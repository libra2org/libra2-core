"""Bounded local service. Six waves on one chain. Proof probes and head probes are distinct."""

import os, time, shutil, sys, json, hashlib, subprocess
from pathlib import Path
from effects import proof, HERE, check, strict
from lab22 import Industry, R, V, save, load
from roles import normalize


def log(x):
    with (R / "observations.ndjson").open("a") as f:
        print(json.dumps(x), file=f, flush=True)
        os.fsync(f.fileno())


class Window(Industry):
    def consensus_trace(self):
        from extract import trace

        return trace(self.d, self.out)

    def probe(self, until):
        while True:
            if (R / "STOP").exists() or shutil.disk_usage(R).free < 40 * 1024**3:
                raise RuntimeError("stop requested or low space")
            now = time.monotonic() - self.origin
            heads = self.versions()
            table = normalize(self.market())
            log(
                dict(
                    elapsed=round(now, 3),
                    heads=heads,
                    epoch=self.epoch(),
                    escrow=table["escrow"],
                    contingent=table["contingent"],
                    gross=sum(p["gross"] for p in table["people"]),
                    reserve=table["reserve"],
                )
            )
            if now >= until:
                break
            time.sleep(min(10, until - now))

    def shift(self, epoch, seed):
        if not epoch:
            self.origin = time.monotonic()
            self.seen = set()
            self.checkpoint = self.d / "proof-probe"
            self.pins(self.checkpoint)
            (self.checkpoint / "proofs").mkdir()
        self.probe(self.plan["arrivals"][epoch])
        # Every operation group starts in fresh processes; same keys and same ledger.
        super().shift(epoch, seed)
        m = normalize(self.market())
        check(m["escrow"] == 0 and m["contingent"] == 0)
        for d in self.dirs.values():
            f = d / "record.ndjson"
            if f.exists():
                for line in f.read_text().splitlines():
                    row = json.loads(line)
                    if row["event"] != "receipt" or row["hash"] in self.seen:
                        continue
                    v, _ = proof(self.checkpoint, self.anchor, row["hash"])
                    check(v["version"] == row["version"])
                    self.seen.add(row["hash"])
        log(
            dict(
                shift=epoch,
                distinctReceipts=len(self.seen),
                elapsed=time.monotonic() - self.origin,
            )
        )
        if epoch == 5:
            self.probe(3600)
            final = normalize(self.market())
            check(final == m and self.seen)
            save(
                self.out / "endurance.json",
                dict(
                    seconds=time.monotonic() - self.origin,
                    probes=len(self.seen),
                    jobs=len(m["jobs"]),
                    open=m["escrow"],
                    contingent=m["contingent"],
                ),
            )


if __name__ == "__main__":
    from release import sha, source

    check(
        sha(R / "window.json") == (R / "freeze.sha256").read_text().split()[0],
        "plan changed",
    )
    plan = load(R / "window.json")
    check(
        plan["files"] == source()
        and plan["duration"] == 3600
        and len(plan["arrivals"]) == 6,
        "source or timing changed",
    )
    check(shutil.disk_usage(R).free > 40 * 1024**3, "insufficient disk")
    with (R / "started").open("x") as marker:
        print(hashlib.sha256(plan["seed"].encode()).hexdigest(), file=marker)
    a = Window("market", 0)
    a.plan = plan
    a.run(plan["seed"])
