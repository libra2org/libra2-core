"""Shared, bounded seven-process lab. All sockets are restricted to loopback."""
from http.client import HTTPException
import fcntl
import json
import os
import re
import shutil
import subprocess as sp
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "crates/libra2-genesis/evolution"))
from network import BIN, EXE, L, V, R, Cell, load, put, sandbox
import ports

MODES = ("native", "reputation", "rotation", "fixed", "adaptive", "explore", "inverted")


class Chain(Cell):
    setup_command = "setup-x"

    def __init__(self, mode):
        if not __debug__ or not (mode in MODES or re.fullmatch("e[012]p[01]c[01]", mode)):
            raise ValueError("unsupported consensus profile")
        super().__init__("x-" + mode)
        self.mode = mode

    def setup(self):
        # Serialize port allocation until every local API is bound.
        with (V / "x-setup.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.boot()

    def boot(self):
        for role in self.peers:
            self.create(role)
        sp.run(sandbox(L / "loopback.sb", EXE, self.setup_command, self.d, self.mode),
               check=True, timeout=120)
        ports.assign(self.d)
        self.cfg = load(self.d / "deployment.json")
        self.apis = load(self.d / "api.json")
        self.pin = load(self.d / "pin.json")
        self.waypoint = self.cfg["anchor"]["waypoint"]
        self.env["LIBRA2_AGENTBFT_LAB_WAYPOINT"] = self.waypoint
        for dest in (self.out, self.d / "owner0", self.d / "owner1", self.d / "owner2"):
            self.pins(dest)
        self.nodes()
        self.until(lambda: self.ready() and min(self.versions()) > 3)
        self.log("committee", mode=self.mode, versions=self.versions(), epoch=self.epoch())

    def pins(self, dest):
        dest.mkdir(exist_ok=True)
        for f in ("deployment.json", "pin.json"):
            shutil.copyfile(self.d / f, dest / f)

    def read(self, i=0, path=""):
        assert self.apis[i].startswith("127.0.0.1:")
        req = urllib.request.Request("http://" + self.apis[i] + "/v1" + path)
        # Read-only retries cover a keepalive reset during node startup.
        # Never resubmit or interpret a disconnected read as absence.
        for delay in (.05, .1, .2, .3, .5, 0):
            try:
                with urllib.request.urlopen(req, timeout=2) as stream:
                    return json.load(stream)
            except urllib.error.HTTPError:
                raise
            except (OSError, HTTPException):
                if not delay:
                    raise
                time.sleep(delay)

    def versions(self):
        return [int(self.read(i)["ledger_version"]) for i in range(7)]

    def epoch(self):
        return int(self.read()["epoch"])

    def ready(self):
        try:
            return all(self.read(i)["chain_id"] == 4 for i in range(7))
        except OSError:
            return False

    def split(self, seats):
        for i in range(7):
            self.kill("v" + str(i))
        self.nodes(split=seats)
        self.until(self.ready)
        self.log("network", connected=seats, versions=self.versions())

    def halted(self):
        for _ in range(4):
            before = self.versions()
            time.sleep(5.2)
            after = self.versions()
            self.log("boundary", before=before, after=after)
            if before == after:
                return before
        raise RuntimeError("unstable boundary")

    def consensus_trace(self):
        rounds, samples, polls = {}, {}, []
        for i in range(7):
            for line in (self.d / f"v{i}.log").read_text(errors="replace").splitlines():
                match = re.search(r"ABFT_ROUND epoch=(\d+) round=(\d+) proposer=(\w+) timeout=(\w+)", line)
                if match:
                    e, n, addr, timeout = match.groups()
                    record = rounds.setdefault((int(e),int(n)), {})
                    record[str(i)] = [addr, timeout == "true"]
                match = re.search(r"ABFT_V1 epoch=(\d+) mode=(\w+) checkpoint=(\d+) rank=(\[.*?\]) history=(\[.*?\]) seats=(\[.*?\]) inference_us=(\d+)",line)
                if match:
                    e, mode, checkpoint, rank, history, seats, latency = match.groups()
                    samples.setdefault(e,{})[str(i)] = dict(mode=mode, checkpoint=int(checkpoint),
                        rank=json.loads(rank), sample=json.loads(history.replace("(","[").replace(")","]")),
                        seats=seats, inference_us=int(latency))
                match = re.search(r"ABFT_PULL round=(\d+) stock_us=(\d+) selected_us=(\d+) empty=(\w+)",line)
                if match:
                    n, stock, selected, empty = match.groups()
                    polls.append([i,int(n),int(stock),int(selected),empty=="true"])
        rows = [dict(epoch=e, round=r, replicas=v) for (e,r),v in sorted(rounds.items())]
        conflicts = [r for r in rows if len(set(v[0] for v in r["replicas"].values())) != 1]
        data = dict(rounds=rows, snapshots=samples, pulls=polls, conflicts=len(conflicts),
                    common=sum(len(x["replicas"])==7 for x in rows))
        put(self.out/"consensus.json", data)
        print(self.name, "common", data["common"], "conflicts", len(conflicts), "epochs", list(samples), flush=True)
        return data


def exercise(mode):
    c = Chain(mode)
    try:
        c.setup()
        c.until(lambda: c.epoch() >= 3, 115)
        time.sleep(5)
        c.kill("v6")
        n = int(c.read()["ledger_version"])
        c.until(lambda: int(c.read()["ledger_version"]) > n+5)
        c.nodes([6])
        c.until(lambda: c.ready() and min(c.versions()) > n+5)
        c.log("restart", versions=c.versions())
    finally:
        c.close()
        data = c.consensus_trace()
    assert data["common"] > 1 and not data["conflicts"]
    if mode in ("adaptive","explore","inverted"):
        assert any(int(k)>=3 and len(v)==7 for k,v in data["snapshots"].items())


if __name__ == "__main__":
    exercise(sys.argv[1] if len(sys.argv) > 1 else "explore")
