"""Fault injection outside both applications. No participant secrets are read."""

import os, sys, signal, time, secrets, shutil, json, subprocess as sp, http.client
from pathlib import Path
from effects import HERE, check
from lab22 import Industry, R, L, load, save, sandbox


class Switch(Industry):
    def start_firm(self, name, verb):
        self.participant = "worker.py"
        if name == "east" and verb == "operate":
            rows = [
                json.loads(s)
                for k in ("keeper", "relief")
                for s in (self.dirs[k] / "record.ndjson").read_text().splitlines()
            ]
            bid = max(
                (q for q in rows if q["event"] == "receipt" and q["op"] == "bid"),
                key=lambda x: x["version"],
            )
            save(self.dirs[name] / "boundary.json", bid["hash"])
            self.participant = HERE / "buyer.py"
        super().start_firm(name, verb)

    def inject(self, m):
        d = self.dirs["east"]
        if not self.launched and (d / "submit").exists():
            intent = load(d / "intent.json")
            blob = (d / "submit").read_bytes()
            conn = http.client.HTTPConnection(self.apis[1], timeout=6)
            conn.request(
                "POST",
                "/v1/transactions",
                blob,
                {"Content-Type": "application/x.libra2.signed_transaction+bcs"},
            )
            r = conn.getresponse()
            data = r.read(8192)
            conn.close()
            check(
                200 <= r.status < 300
                and json.loads(data)["hash"] == "0x" + intent["h"],
                data[:200],
            )
            p = self.actors.pop("east")
            os.killpg(p.pid, signal.SIGKILL)
            check(p.wait(5) == -9)
            # The queue accepted a POST, but the old observer can still see an
            # empty table here. Do not drain the workers on that stale observation.
            from roles import normalize

            self.until(
                lambda: any(
                    j["id"] == intent["t"]["id"]
                    for j in normalize(self.market())["jobs"]
                ),
                35,
            )
            m.update(normalize(self.market()))
            self.launched = True
            self.off.add("east")
            x = self.d / "clean"
            self.pins(x)
            c = self.anchor
            save(
                x / "trust.json",
                dict(
                    pin=c["pin"],
                    waypoint=c["waypoint"],
                    addresses={"publisher": c["addresses"]["publisher"]},
                ),
            )
            save(x / "intent.json", intent)
            save(self.out / "handoff.json", dict(dropped=True, clientExit=-9, **intent))
            print("reply withheld, client terminated", intent["h"], flush=True)
        if not self.launched:
            return
        super().inject(m)
        if self.gateway and not self.checked:
            x = self.d / "clean"
            rule = x / "policy.sb"
            rule.write_text(
                (L / "loopback.sb").read_text()
                + f'\n(deny file-read-data file-write* (subpath "{self.d.parent}") (subpath "{R.parent}"))\n(deny file-write* (subpath "{self.d.parent.parent}"))\n(allow file-read-data file-write* (subpath "{x}"))\n'
            )
            sp.run(
                sandbox(rule, sys.executable, "-B", HERE / "replace.py"),
                cwd=x,
                check=True,
                timeout=50,
            )
            for k in ("pending-state", "replacement"):
                shutil.copyfile(x / (k + ".json"), self.out / (k + ".json"))
            self.checked = True
            print("clean application verified missing job", flush=True)


if __name__ == "__main__":
    seed = secrets.token_hex(32)
    import hashlib

    with (R / "started").open("x") as marker:
        print(hashlib.sha256(seed.encode()).hexdigest(), file=marker)
    check(sys.argv[1] in ("last", "gone", "fallback", "fixed", "silent"))
    a = Switch(sys.argv[1], 0)
    a.launched = a.checked = False
    a.run(seed)
    check(a.checked)
