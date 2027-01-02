"""Reachable binding limits on the unchanged XXII reference deployment. No charter change."""

import hashlib, secrets, shutil, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "standard"))
from effects import check
from lab22 import Industry, R, save, load, caught_up, audit
from roles import normalize, PRIMES


class Limits(Industry):
    def run(self, seed):
        self.seed = seed
        self.losses = []
        self.off = set()
        self.gateway = False
        try:
            self.prepare()
            for n in PRIMES[:2]:
                self.start_firm(n, "operate")
            self.participant = HERE / "drive.py"
            Industry.start_firm(self, "east", "drive")
            p = self.actors.pop("east")
            rc = p.wait(400)
            rows = load(self.dirs["east"] / "limits.json") if (self.dirs["east"] / "limits.json").exists() else dict(rows=[])
            save(self.out / "limits.json", dict(rows, exit=rc, charter="XXII reference (continuity/workshop)", source=self.anchor["source"]))
            print("limits drive exit", rc, [(r["expected"], r["success"], r["execution"]) for r in rows["rows"]], flush=True)
            for n in list(self.actors):
                (self.dirs[n] / "pause").touch()
            # A supplier that tried to subcontract for the saturated root is refused by the same
            # charter rule the drive just reached; that refusal is evidence, not an error.
            refused = {}
            for n in list(self.actors):
                rc = self.actors.pop(n).wait(60)
                if rc:
                    tail = (self.d / (n + ".log")).read_text()[-400:]
                    check("MoveAbort" in tail and "code: 3" in tail, (n, rc, tail))
                    refused[n] = tail.strip().splitlines()[-1]
            limits = load(self.out / "limits.json")
            limits["suppliersRefusedByCap"] = refused
            (self.out / "limits.json").write_text(__import__("json").dumps(limits, indent=1, sort_keys=True))
            tip = int(self.read()["ledger_version"])
            self.until(lambda: caught_up(self.read, tip) and self.epoch() >= 3, 260)
            receipts = self.snapshot()
        finally:
            for n in list(self.actors):
                self.halt(n)
            self.close()
        self.consensus_trace()
        audit(self.out, receipts)
        save(self.out / "reveal.json", dict(seed=seed))
        with (R / "trial").open("x") as f:
            print(self.out.name, file=f)


if __name__ == "__main__":
    seed = secrets.token_hex(32)
    with (R / "started").open("x") as f:
        print(hashlib.sha256(seed.encode()).hexdigest(), "limits", file=f)
    Limits("healthy", 0).run(seed)
