"""One hour on one seven-seat deployment of the exit charter, with two empty-start replacements.

Six waves of the XXII market, ten-second probes between them, two read-only replacements
(Python at wave 0, Node at wave 1) that start from nothing but a trust anchor and a
principal, a quiet interval to the hour, a drain to zero escrow and zero contingent cover,
and a bounded export of the consensus trace in pages of at most 4 MiB.
``python window.py freeze`` then ``python window.py start``.
"""

import hashlib, json, os, secrets, shutil, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "standard"))
from effects import check
from endurance import Window, log
from lab22 import R, L, V, save, load, sandbox
from roles import normalize

LIMIT = 4 * 1024**2


def sha(data):
    return hashlib.sha256(data).hexdigest()


def split(data):
    check(0 < len(data) <= 32 * 1024**2)
    return [data[n : n + LIMIT] for n in range(0, len(data), LIMIT)]


def verify_pages(directory, digest):
    body = (directory / "pages.json").read_bytes()
    check(len(body) < 4096 and sha(body) == digest)
    manifest = json.loads(body)
    check(1 <= len(manifest["pages"]) <= 8)
    b = bytearray()
    for i, key in enumerate(manifest["pages"]):
        page = directory / f"part{i}"
        check(not page.is_symlink() and 0 < page.stat().st_size <= LIMIT)
        raw = page.read_bytes()
        check(sha(raw) == key)
        b.extend(raw)
    check(sha(b) == manifest["whole"])
    return bytes(b)


def export(directory, data):
    directory.mkdir()
    parts = split(data)
    for i, chunk in enumerate(parts):
        with (directory / f"part{i}").open("xb") as f:
            f.write(chunk)
    save(directory / "pages.json", dict(whole=sha(data), pages=list(map(sha, parts))))
    token = sha((directory / "pages.json").read_bytes())
    check(verify_pages(directory, token) == data)
    return token


class Sustained(Window):
    def package_profile(self, package):
        shutil.copyfile(HERE / "workshop/sources/exit.move", package / "sources/industry.move")

    def isolated(self, name, cmd, timeout):
        d = self.d / name
        rule = d / "policy.sb"
        rule.write_text(
            (L / "loopback.sb").read_text()
            + f'\n(deny file-read-data file-write* (subpath "{self.d.parent}") (subpath "{R.parent}"))\n(deny file-write* (subpath "{V}"))\n(allow file-read-data file-write* (subpath "{d}"))\n'
        )
        env = {k: os.environ[k] for k in ("PATH", "NODE", "V", "BIN")}
        env.update(TMPDIR=str(d), HOME=str(d), NO_PROXY="*", PYTHONDONTWRITEBYTECODE="1", ALINK_PY=sys.executable,
                   PYTHONPATH=str(HERE.parents[2] / "libra2-python-sdk"), PYTHONNOUSERSITE="1")
        import subprocess as sp
        with (self.d / (name + ".log")).open("ab") as logf:
            return sp.run(sandbox(rule, *cmd), env=env, cwd=d, stdout=logf, stderr=logf, timeout=timeout).returncode

    def shift(self, epoch, seed):
        super().shift(epoch, seed)
        if epoch in (0, 1):
            name = "replacement" + str(epoch)
            d = self.d / name
            self.pins(d)
            which = "east" if epoch == 0 else "west"
            save(d / "trust.json", dict(pin=self.pin, waypoint=self.waypoint, minimum=0, introduced=0, principal=self.anchor["addresses"][which],
                                        addresses={"publisher": self.anchor["addresses"]["publisher"]}, url="http://" + self.apis[0] + "/v1"))
            node = epoch == 1
            cmd = [os.environ["NODE"], HERE / "client.mjs", "inspect"] if node else [sys.executable, "-B", HERE / "client.py", "inspect"]
            t0 = time.time_ns()
            rc = self.isolated(name, cmd, 240)
            result = dict(exit=rc, ns=time.time_ns() - t0)
            for f in ("scope.json", "obligations.json"):
                if (d / f).exists():
                    result[f.split(".")[0]] = load(d / f)
            save(self.out / (name + ".json"), result)
            log(dict(reader="node" if node else "python", epoch=epoch, exit=rc, rows=len(result.get("scope", {}).get("proved", {}).get("rows", []))))


def freeze_files():
    files = [
        *(HERE.parent / "continuity").glob("*.py"),
        *(HERE.parent / "standard").glob("*.py"),
        *(HERE.parent / "standard").glob("*.mjs"),
        *(HERE.parent / "continuity/workshop/sources").glob("*.move"),
        *HERE.glob("*.py"),
        *HERE.glob("*.mjs"),
        *(HERE / "workshop/sources").glob("*.move"),
    ]
    return {str(f.relative_to(HERE.parent)): sha(f.read_bytes()) for f in sorted(files)}


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        check(not any(R.iterdir()))
        plan = dict(seed=secrets.token_hex(32), arrivals=[0, 180, 420, 950, 1800, 2680], duration=3600, files=freeze_files(),
                    actors="market", charter="exit", probe="10s between shifts", ceiling=LIMIT)
        save(R / "plan.json", plan)
        with (R / "freeze.sha256").open("x") as f:
            print(sha((R / "plan.json").read_bytes()), file=f)
    else:
        check(sys.argv[1] == "start" and shutil.disk_usage(R).free > 40 * 1024**3)
        plan = load(R / "plan.json")
        check(plan["files"] == freeze_files() and plan["duration"] == 3600 and sha((R / "plan.json").read_bytes()) == (R / "freeze.sha256").read_text().strip(), "plan changed")
        with (R / "started").open("x") as f:
            print(time.time_ns(), file=f)
        fixture = bytes(LIMIT + 1)
        digest = export(R / "test", fixture)
        (R / "test/part1").write_bytes(b"!")
        try:
            verify_pages(R / "test", digest)
        except ValueError:
            pass
        else:
            raise ValueError("altered page accepted")
        (R / "test/part1").write_bytes(fixture[-1:])
        a = Sustained("market", 0)
        a.plan = plan
        a.run(plan["seed"])
        f = a.out / "consensus.json"
        key = export(a.out / "trace", f.read_bytes())
        f.rename(a.d / "full-trace.json")
        save(a.out / "manifest.json", dict(trace=key, pages="<= 4 MiB each"))
