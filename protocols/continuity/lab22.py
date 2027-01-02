"""Disposable industry bootstrap. The dispatcher knows no signing keys or commercial choices."""

import concurrent.futures as cf
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys

from roles import (
    BACKUPS,
    NOMINEES,
    KEEPERS,
    cost,
    opportunity,
    SCENARIOS,
    ACTORS,
    CLIENTS,
    SHOPS,
    PRIMES,
    FIRMS,
    ROUTES,
    OPERATORS,
    check,
    demand,
    normalize,
)
import secrets, time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "stranger"))
from campaign import (
    Trial,
    R,
    V,
    L,
    BIN,
    audit,
    caught_up,
    cmds,
    load,
    sandbox,
    save,
    short,
)


class Industry(Trial):
    accounts = ACTORS
    operators = OPERATORS
    routes = ROUTES
    nominee = NOMINEES
    participant = "worker.py"

    def package_profile(self, package):
        """Leave the historical package unchanged unless a new trial specializes it."""

    def prepare(self):
        self.setup()
        self.new("seed", fund=False)
        for name in self.accounts:
            self.new(name)
            self.dirs[name] = self.d / ("person-" + name)
        self.target = self.addr["publisher"] + "::lot"
        dest = self.d / "package.json"
        # Give simultaneous deployments separate compiler workspaces.
        package = self.d / "package"
        shutil.copytree(HERE / "workshop" / "sources", package / "sources")
        # Avoid publishing host-specific checkout paths in package metadata.
        (self.d / "libra2-move").symlink_to(
            HERE.parents[1] / "libra2-move", target_is_directory=True
        )
        manifest = (
            (HERE / "workshop" / "Move.toml")
            .read_text()
            .replace("../../../libra2-move", "../libra2-move")
        )
        (package / "Move.toml").write_text(manifest)
        self.package_profile(package)
        sp.run(
            sandbox(
                L / "offline.sb",
                BIN / "libra2",
                "move",
                "build-publish-payload",
                "--package-dir",
                package,
                "--named-addresses",
                "institution=" + self.addr["publisher"],
                "--included-artifacts",
                "none",
                "--json-output-file",
                dest,
                "--skip-fetch-latest-git-deps",
                "--assume-yes",
            ),
            check=True,
            timeout=900,
        )
        self.send(
            "publisher",
            "publish_package_txn",
            *[x["value"] for x in load(dest)["args"]],
        )
        (self.d / "owner0/keys").unlink()
        self.anchor = dict(
            pin=self.pin,
            kind=self.kind,
            index=self.index,
            waypoint=self.waypoint,
            addresses={n: short(x) for n, x in self.addr.items()},
            until=int(self.read()["ledger_timestamp"]) // 1000000 + 3000,
            payload=hashlib.sha256(dest.read_bytes()).hexdigest(),
            source=hashlib.sha256(
                (package / "sources/industry.move").read_bytes()
            ).hexdigest(),
            revision=sp.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        )
        shutil.copyfile(dest, self.out / "package.json")
        for name, d in self.dirs.items():
            self.pins(d)
        for i, name in enumerate(self.operators + FIRMS):
            d = self.dirs[name]
            children = {
                name + "-" + k: str(self.dirs[name + "-" + k])
                for k in self.routes.get(name, ())
            }
            allowed = " ".join(
                '(subpath "' + path + '")' for path in [str(d), *children.values()]
            )
            (d / "policy.sb").write_text(
                (L / "loopback.sb").read_text()
                + f"""
(deny file-read-data file-write* (subpath "{V}/private") (subpath "{V}/runs"))
(deny file-write* (subpath "{V}"))
(allow file-read-data file-write* {allowed})
"""
            )
            language = self.langs[i % 3] if name in FIRMS else "python"
            save(
                d / "firm.json",
                dict(
                    self.anchor,
                    name=name,
                    basis=cost(self.seed, name),
                    nominee=(
                        self.anchor["addresses"][self.nominee[name]]
                        if name in self.nominee
                        else secrets.token_hex(32)
                    ),
                    sdk=cmds()[language],
                    language=language,
                    children=children,
                    apis=["http://" + x + "/v1" for x in self.apis[1::-1]],
                ),
            )
        save(
            self.out / "anchor.json",
            dict(
                self.anchor,
                languages={
                    n: load(self.dirs[n] / "firm.json")["language"] for n in FIRMS
                },
            ),
        )
        for n in ("publisher", "registry", "steward"):
            self.batch([n], "admit")
        self.batch(FIRMS[:-1], "admit")
        self.batch(BACKUPS[:-1], "admit")
        self.batch(CLIENTS + PRIMES[:-1], "grants")
        self.batch(KEEPERS, "bid")

    def start_firm(self, name, verb):
        d = self.dirs[name]
        (d / "pause").unlink(missing_ok=True)
        env = {k: os.environ[k] for k in ("PATH", "BIN", "HOME", "V", "NODE")}
        env.update(
            PYTHONPATH=str(HERE.parents[2] / "libra2-python-sdk"),
            TMPDIR=str(d),
            NO_PROXY="*",
            TOKIO_WORKER_THREADS="1",
            RAYON_NUM_THREADS="1",
            PYTHONNOUSERSITE="1",
        )
        with (self.d / (name + ".log")).open("ab") as log:
            p = sp.Popen(
                sandbox(
                    d / "policy.sb", sys.executable, "-B", HERE / self.participant, verb
                ),
                env=env,
                cwd=d,
                start_new_session=True,
                stdout=log,
                stderr=log,
            )
        self.actors[name] = p

    def wait_firm(self, n, timeout=150):
        rc = self.actors[n].wait(timeout)
        if rc:
            raise RuntimeError((n, rc, self.d))
        del self.actors[n]

    def batch(self, names, verb):
        for n in names:
            self.start_firm(n, verb)
        for n in names:
            self.wait_firm(n)
        print(verb, names, flush=True)

    def remove(self, j, names):
        for name in names:
            if name in self.actors:
                self.halt(name)
            self.off.add(name)
        self.losses.append(
            dict(
                job=j["id"],
                state=j["state"],
                names=names,
                version=self.read()["ledger_version"],
                ms=int(time.time() * 1000),
            )
        )
        save(self.out / "loss.json", self.losses)

    def inject(self, m):
        who = {short(v): k for k, v in self.addr.items()}
        for j, c in zip(m["jobs"], m["covers"], strict=True):
            if (
                j["stage"] == 1
                and not self.losses
                and self.kind
                in ("last", "fixed", "silent", "unpaid", "fallback", "split", "gone")
                and j["state"] == (1 if self.kind == "gone" else 2)
            ):
                names = [who[j["supplier"]], who[j["owner"]]]
                if self.kind == "fallback" and c["preferred"] != "0" * 64:
                    names.append(who[c["preferred"]])
                self.remove(j, names)
                self.kill("v1")
                self.gateway = True

                return
            if (
                j["stage"] == 2
                and j["state"] == 1
                and self.kind in ("stranger", "failed", "nosteward", "noheir")
            ):
                prime = who[j["root"]]
                if prime != "entrant":
                    continue
                if not self.losses:
                    names = [prime, who[j["supplier"]]]
                    if self.kind == "nosteward":
                        names.append("steward")
                    if self.kind == "noheir":
                        names.append(NOMINEES[prime])
                    self.remove(j, names)
                elif (
                    self.kind == "failed"
                    and len(self.losses) == 1
                    and j["generation"] == 2
                ):
                    self.remove(j, [who[j["supplier"]]])

    def shift(self, epoch, seed):
        if epoch == 1:
            for n in ("registry", "steward", "entrant"):
                self.batch([n], "admit" if n == "entrant" else "arrival")
            self.batch(BACKUPS[-1:], "admit")
            self.batch(CLIENTS + ("entrant",), "arrival")
        for n in CLIENTS:
            save(self.dirs[n] / "need.json", opportunity(seed, epoch, n, self.kind))
        for n in (
            KEEPERS
            + ("steward",)
            + (BACKUPS if epoch else BACKUPS[:-1])
            + PRIMES[: 3 if epoch else 2]
            + SHOPS
            + CLIENTS
        ):
            if n not in self.off:
                self.start_firm(n, "operate")
        deadline = time.monotonic() + 200
        while time.monotonic() < deadline:
            for n, p in list(self.actors.items()):
                if p.poll() is not None:
                    self.wait_firm(n)
                    check(n in CLIENTS, "early exit")
            m = normalize(self.market())
            self.inject(m)
            if not any(n in self.actors for n in CLIENTS):
                if not any(j["state"] < 4 for j in m["jobs"]):
                    break
                if (
                    self.kind == "unpaid"
                    and int(self.read()["ledger_timestamp"]) // 1000000
                    > m["jobs"][0]["review"] + 10
                ):
                    break
            time.sleep(0.24)
        else:
            raise TimeoutError("shift")
        for n in self.actors:
            (self.dirs[n] / "pause").touch()
        for n in list(self.actors):
            self.wait_firm(n, 45)
        if self.gateway:
            self.nodes([1])
            self.until(
                lambda: caught_up(self.read, int(self.read()["ledger_version"]) - 15),
                200,
            )
            self.gateway = False
        if self.kind != "unpaid":
            self.batch(tuple(n for n in KEEPERS if n not in self.off), "draw")
        save(self.out / f"shift-{epoch}.json", normalize(self.market()))
        print("shift", epoch, len(m["jobs"]), m["escrow"], flush=True)

    def run(self, seed):
        self.seed = seed
        self.losses = []
        self.off = set()
        self.gateway = False
        try:
            self.prepare()
            if self.kind == "split":
                self.fault()
                self.until(
                    lambda: caught_up(
                        self.read, int(self.read()["ledger_version"]) - 15
                    ),
                    200,
                )
            for i in range(
                6
                if self.kind in ("market", "stranger")
                else 2 if self.kind in ("failed", "nosteward", "noheir") else 1
            ):
                self.shift(i, seed)
            tip = int(self.read()["ledger_version"])
            self.until(lambda: caught_up(self.read, tip) and self.epoch() >= 3, 260)
            receipts = self.snapshot()
        finally:
            for n in list(self.actors):
                self.halt(n)
            self.close()
        self.consensus_trace()
        audit(self.out, receipts)
        for n, d in self.dirs.items():
            for kind in ("business", "record"):
                p = d / (kind + ".ndjson")
                if p.exists():
                    shutil.copyfile(p, self.out / (n + "-" + kind + ".ndjson"))
        save(self.out / "reveal.json", dict(seed=seed))
        with (R / "trial").open("x") as f:
            print(self.out.name, file=f)


if __name__ == "__main__":
    kind = sys.argv[1]
    check(kind in SCENARIOS)
    seed = (R / "input").read_text().strip()
    with (R / "started").open("x") as f:
        print(hashlib.sha256(seed.encode()).hexdigest(), file=f)
    Industry(kind, int(sys.argv[2])).run(seed)
