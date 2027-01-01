"""Counterfactuals on one isolated seven-seat deployment with separate sponsors' rights."""

import os, time, secrets, sys, signal, http.client, shutil
from effects import *
from lab22 import Industry, save, load, R, V, KEEPERS, CLIENTS, caught_up, audit
from roles import normalize, opportunity
from native19 import readproof


class Worlds(Industry):
    def start_firm(self, name, verb):
        self.participant = (
            HERE / "controller.py"
            if name == "west" and verb in ("admit", "grants", "revoke")
            else "worker.py"
        )
        if verb == "operate" and name in CLIENTS:
            self.participant = HERE / "buyer.py"
        super().start_firm(name, verb)

    def attempt(self, name, index, h, skip=None):
        d = self.dirs[name]
        goal = opportunity(self.seed, index, name, "last")
        goal.update(local=630000, value=690000)
        save(d / "need.json", goal)
        save(d / "boundary.json", h)
        if skip:
            save(d / "exclude.json", skip)
            for item in ["submit", "intent.json"]:
                (d / item).rename(d / ("blocked-" + item))
        self.start_firm(name, "operate")
        self.wait(lambda: (d / "submit").is_file(), 40)
        self.halt(name)
        intent = load(d / "intent.json")
        save(self.out / (name + str(index) + ".json"), intent)
        return intent, (d / "submit").read_bytes()

    def post(self, blob, h):
        conn = http.client.HTTPConnection(self.apis[0], timeout=6)
        try:
            conn.request(
                "POST",
                "/v1/transactions",
                blob,
                {"Content-Type": "application/x.libra2.signed_transaction+bcs"},
            )
            r = conn.getresponse()
            x = r.read(8192)
            check(200 <= r.status < 300 and json.loads(x)["hash"] == "0x" + h, x[:200])
        finally:
            conn.close()
        for _ in range(20):
            try:
                return readproof(self.d / "reader", self.pin, self.waypoint, h, True)
            except ValueError:
                time.sleep(0.5)
        raise ValueError("no final receipt")

    def run(self, seed):
        self.seed = seed
        self.off = set()
        self.losses = []
        self.gateway = False
        try:
            self.prepare()
            rd = self.d / "reader"
            self.pins(rd)
            (rd / "proofs").mkdir()
            bids = [
                json.loads(x)
                for k in KEEPERS
                for x in (self.dirs[k] / "record.ndjson").read_text().splitlines()
            ]
            boundary = max(
                (x for x in bids if x.get("op") == "bid"), key=lambda x: x["version"]
            )["hash"]
            missing, blob = self.attempt("east", 0, boundary)
            stale, signed = self.attempt("west", 0, boundary)
            self.batch(["west"], "revoke")
            revocation = next(
                json.loads(x)["hash"]
                for x in (self.dirs["west"] / "record.ndjson").read_text().splitlines()
                if json.loads(x).get("op") == "suspend"
            )
            after, m = proof(rd, self.anchor, revocation)
            check(one(m["grants"], "agent", stale["t"]["worker"])["revoked"])
            abort = self.post(signed, stale["h"])
            check(
                not abort["success"]
                and abort["payer"] == stale["t"]["worker"]
                and abort["sequence"] == stale["t"]["sequence"]
                and abort["gas"] > 0
            )
            expiry = missing["t"]["expiry"]
            # Waiting is permitted. The endpoint's clock alone never clears exposure.
            self.until(
                lambda: int(self.read()["ledger_timestamp"]) // 1000000 > expiry, 45
            )
            control, data = self.attempt("west", 1, revocation, stale["t"]["seller"])
            check(control["t"]["worker"] != stale["t"]["worker"])
            self.post(data, control["h"])
            tx, latest = proof(rd, self.anchor, control["h"], False)
            (job,) = latest["jobs"]
            check(job["id"] == control["t"]["id"] and job["expires"] - 40 > expiry)
            for x in (missing, stale):
                check(all(j["id"] != x["t"]["id"] for j in latest["jobs"]))
            save(
                self.out / "boundary-proof.json",
                dict(
                    never=missing["h"],
                    deadline=expiry,
                    aborted=stale["h"],
                    abortedGas=abort["gas"],
                    revocation=revocation,
                    control=control["h"],
                    observedTime=job["expires"] - 40,
                    boundary=tx["version"],
                ),
            )
            for n in KEEPERS:
                self.start_firm(n, "operate")
            self.wait(lambda: normalize(self.market())["jobs"][0]["state"] == 5, 85)
            for n in KEEPERS:
                (self.dirs[n] / "pause").touch()
            for n in KEEPERS:
                self.wait_firm(n)
            self.batch(KEEPERS, "draw")
            tip = int(self.read()["ledger_version"])
            self.until(lambda: caught_up(self.read, tip), 100)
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
        print(hashlib.sha256(seed.encode()).hexdigest(), file=f)
    Worlds("last", 0).run(seed)
