"""One scripted constitutional fault trial on disposable, local chain 4."""

import concurrent.futures as cf
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys

from cases import ACTORS, plan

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


class Constitution(Trial):
    def prepare(self):
        self.setup()
        self.new("seed", fund=False)
        for name in ACTORS:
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
            kind="constitution",
            manifest="relative",
            keeper="two-endpoint",
            pin=self.pin,
            waypoint=self.waypoint,
            addresses={n: short(a) for n, a in self.addr.items()},
            until=self.now() + 1800,
            source=hashlib.sha256(
                (package / "sources/constitution.move").read_bytes()
            ).hexdigest(),
            payload=hashlib.sha256(dest.read_bytes()).hexdigest(),
            revision=sp.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        )
        save(self.out / "anchor.json", self.anchor)
        shutil.copyfile(dest, self.out / "package.json")
        self.cases = plan(self.anchor)
        for name, d in self.dirs.items():
            self.pins(d)
            save(
                d / "local.json",
                dict(
                    self.anchor,
                    type=name,
                    sdk=cmds()["python"],
                    apis=["http://" + x + "/v1" for x in self.apis[:2]],
                ),
            )
            rule = (
                (L / "loopback.sb").read_text()
                + f"""
(deny file-read-data file-write* (subpath "{V}/private") (subpath "{R}"))
(deny file-write* (subpath "{V}"))
(allow file-read-data file-write* (subpath "{d}"))
"""
            )
            (d / "policy.sb").write_text(rule)

    def now(self):
        return int(self.read()["ledger_timestamp"]) // 1_000_000

    def execute(self, label):
        d = self.dirs["relay" if label == "watch" else self.cases[label]["who"]]
        env = {k: os.environ[k] for k in ("PATH", "BIN", "HOME", "V")}
        env.update(
            PYTHONPATH=str(HERE.parents[2] / "libra2-python-sdk"),
            TMPDIR=str(d),
            NO_PROXY="*",
            TOKIO_WORKER_THREADS="1",
            RAYON_NUM_THREADS="1",
            PYTHONNOUSERSITE="1",
        )
        result = sp.run(
            sandbox(d / "policy.sb", sys.executable, "-B", HERE / "actor.py", label),
            env=env,
            cwd=d,
            check=True,
            stdout=sp.PIPE,
            timeout=200,
        )
        row = json.loads(result.stdout)
        for item in row if label == "watch" else [row]:
            print(item["label"], item["version"], item["success"], flush=True)
        return row

    def run(self):
        try:
            self.prepare()
            trace = []
            for label in self.cases:
                if label == "second":
                    continue
                if label == "first":
                    with cf.ThreadPoolExecutor(2) as pool:
                        trace.extend(pool.map(self.execute, ("first", "second")))
                elif label == "no-parties":
                    trace.extend(self.execute("watch"))
                elif label == "timeout":
                    continue
                else:
                    trace.append(self.execute(label))
                save(self.out / "trace.json", trace)
            tip = int(self.read()["ledger_version"])
            self.until(lambda: caught_up(self.read, tip) and self.epoch() >= 3, 260)
            receipts = self.snapshot()
        finally:
            self.close()
        self.consensus_trace()
        audit(self.out, receipts)
        (R / "trial").write_text(self.out.name + "\n")


if __name__ == "__main__":
    Constitution("constitution", 0).run()
