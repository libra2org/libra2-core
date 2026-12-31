"""Unscored resilience deployments and a separate, unprimed demand stream."""

import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time

from policy import CLIENTS, FIRMS, PRIMES, SHOPS, check, normalize
from turnover import (
    ACCOUNTS,
    OFFICES,
    BACKUPS,
    NOMINEES,
    NETWORK,
    SCENARIOS,
    opportunity,
)
from study import source, digest
from trial21 import Industry, R, save, short

HERE = Path(__file__).resolve().parent


def signer_layout(kind, languages):
    # The drill targets west's Python SDK. Extra offices count towards the
    # bootstrap rotation, so make the choice explicit before funding.
    layout = list(languages)
    if kind == "crash":
        west = (OFFICES + FIRMS).index("west") % len(layout)
        original = layout.index("python")
        layout[west], layout[original] = layout[original], layout[west]
    return layout


class Continuity(Industry):
    accounts = ACCOUNTS
    operators = OFFICES
    routes = NETWORK
    nominee = NOMINEES
    participant = "successor.py"

    def prepare(self):
        self.langs = signer_layout(self.kind, self.langs)
        super().prepare()

    def remove(self, job, names):
        # No credential, private quote, actor log or replacement is consulted.
        for n in names:
            self.halt(n)
        self.removals.append(dict(job=job["id"], actors=names))
        save(self.out / "loss.json", self.removals)

    def shock(self, m):
        if self.kind not in ("absent", "loss", "open", "exhausted"):
            return
        if len(self.removals) >= (2 if self.kind == "exhausted" else 1):
            return
        for j in m["jobs"]:
            if j["stage"] != 2 or j["state"] != 1:
                continue
            who = {short(x): n for n, x in self.addr.items()}
            prime = who[j["root"]]
            shop = who[j["supplier"]]
            if self.removals:
                if j["generation"] == 2:
                    self.remove(j, [shop])
                return
            if self.kind == "absent":
                self.remove(j, [prime, who[j["owner"]]])
            else:
                self.remove(j, [prime, shop])
            return

    def shift(self, epoch, seed):
        if not epoch:
            self.removals = []
        unavailable = (
            set()
            if self.kind == "absent"
            else {n for e in self.removals for n in e["actors"]}
        )
        for n in CLIENTS:
            save(self.dirs[n] / "need.json", opportunity(seed, epoch, n, self.kind))
        if epoch == 1:
            for n in ("registry", "steward", "entrant"):
                self.batch([n], "arrival")
            self.batch([n for n in PRIMES if n not in unavailable], "arrival")
        # Both nominees and the steward watch independently from shift zero.
        # The failed homes remain sandbox-denied. No process obtains a lost key.
        for n in (
            ("keeper", "steward")
            + BACKUPS
            + PRIMES
            + (SHOPS if epoch else SHOPS[:-1])
            + CLIENTS
        ):
            if n not in unavailable:
                self.start_firm(n, "operate")
        deadline = time.monotonic() + 200
        while time.monotonic() < deadline:
            for n, p in list(self.actors.items()):
                if p.poll() is not None:
                    self.wait_firm(n)
                    check(n in CLIENTS, "operator exited")
            m = normalize(self.market())
            if epoch == 0:
                self.shock(m)
            if not any(n in self.actors for n in CLIENTS) and not any(
                j["state"] < 4 for j in m["jobs"]
            ):
                break
            time.sleep(0.25)
        else:
            raise TimeoutError("outstanding claims")
        for n in self.actors:
            (self.dirs[n] / "pause").touch()
        for n in list(self.actors):
            self.wait_firm(n, 45)
        m = normalize(self.market())
        check(m["escrow"] == 0)
        save(self.out / f"shift-{epoch}.json", m)
        print("shift", epoch, len(m["jobs"]), m["escrow"], flush=True)


def sources():
    return dict(
        source(),
        **{
            n: digest(HERE / n)
            for n in (
                "continuity.py",
                "turnover.py",
                "successor.py",
                "interrupted.py",
                "continuity-plan.json",
            )
        },
    )


def register():
    check(not any(R.iterdir()), "empty run required")
    commitments = {}
    shared = secrets.token_hex(32)
    for kind in SCENARIOS:
        d = R / kind
        d.mkdir()
        seed = secrets.token_hex(32) if kind == "open" else shared
        (d / "input").write_text(seed)
        commitments[kind] = hashlib.sha256(seed.encode()).hexdigest()
    save(
        R / "freeze.json",
        dict(
            sources=sources(),
            seeds=commitments,
            revision=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
        ),
    )


def execute(kind):
    import os

    check(kind in SCENARIOS)
    freeze = json.loads((R / "freeze.json").read_bytes())
    check(freeze["sources"] == sources(), "changed campaign")
    check(
        freeze["revision"]
        == subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "changed checkout",
    )
    d = R / kind
    with (d / "started").open("x") as f:
        check(
            hashlib.sha256((d / "input").read_bytes()).hexdigest()
            == freeze["seeds"][kind]
        )
        print(freeze["seeds"][kind], file=f)
    try:
        subprocess.run(
            [sys.executable, "-B", __file__, "trial", kind],
            check=True,
            env=dict(os.environ, R=str(d)),
            timeout=2400,
        )
    except (OSError, subprocess.SubprocessError) as e:
        save(d / "failure.json", dict(reason=str(e)))
        raise


if __name__ == "__main__":
    if sys.argv[1:] == ["register"]:
        register()
    elif len(sys.argv) == 3 and sys.argv[1] == "execute":
        execute(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == "trial":
        kind = sys.argv[2]
        with (R / "launched").open("x") as f:
            print(kind, file=f)
        Continuity(kind, SCENARIOS.index(kind)).run((R / "input").read_text())
    else:
        raise SystemExit("register or execute <scenario>")
