"""A cold nominee can request succession but cannot ratify or replenish it."""

import json
import sys
import time

from firm import Firm, HOME, check, native19, record
from ledger21 import decode
from policy import PRIMES, CLIENTS, SHOPS, LIMIT
from turnover import BACKUPS, NETWORK, NOMINEES, interruption


class Participant(Firm):
    routes = NETWORK
    producers = PRIMES + BACKUPS
    offices = dict(
        Firm.offices,
        steward=["permit", "rotate"],
        **{n: ["rotate", "grant", "deliver", "consume", "hold"] for n in BACKUPS},
    )

    def __init__(self):
        super().__init__()
        if self.name in BACKUPS:
            self.principal = next(n for n, h in NOMINEES.items() if h == self.name)
            self.id = self.a[self.principal]
        self.checked = set()

    def send(self, key, op, *args):
        # Kill just the isolated Python signer. Its supervising wallet retains
        # the same mandate, retries the exact durable bytes via endpoint two
        # and requires a verified receipt before the next authorization.
        if self.c["kind"] != "crash" or key != "west" or op not in ("join", "grant"):
            return super().send(key, op, *args)
        check(self.c["language"] == "python")
        phase = (
            "signed"
            if op == "join"
            else ("submitted" if args[2] == self.a["forge"] else "final")
        )
        marker = HOME / ("crash-" + phase + ".json")
        check(not marker.exists())
        wallet = self.wallet(key)
        original = wallet.c["sdk"]
        from pathlib import Path

        wallet.c["sdk"] = [
            original[0],
            "-B",
            str(Path(__file__).with_name("interrupted.py")),
            phase,
        ]
        try:
            super().send(key, op, *args)
        finally:
            wallet.c["sdk"] = original
        evidence = json.loads(marker.read_bytes())
        receipt = json.loads((HOME / "record.ndjson").read_text().splitlines()[-1])
        check(
            receipt["event"] == "receipt"
            and receipt["success"]
            and receipt["hash"] == evidence["hash"]
            and not (HOME / "pending.json").exists()
        )
        record("reconciled", **evidence, version=receipt["version"])

    def admit(self, late=False):
        if self.name in BACKUPS:
            check(not late)
            self.send(self.name, "rotate", self.id)
        else:
            super().admit(late)

    def certify(self, job):
        # State from REST is only a hint. Require a final timeout on the
        # nominated principal's exact generation-one invoice.
        if job["id"] in self.checked:
            return
        end = int(self.read("")["ledger_version"]) + 1
        for _ in range(32):
            start = max(0, end - 100)
            page = self.read(f"/transactions?start={start}&limit={end-start}")
            for row in reversed(page):
                if not (
                    row.get("success")
                    and row.get("payload", {})
                    .get("function", "")
                    .endswith("::lot::refund")
                ):
                    continue
                h = native19.short(row["hash"])
                (HOME / "proofs").mkdir(exist_ok=True)
                receipt = native19.readproof(
                    HOME, self.pin, self.c["waypoint"], h, True
                )
                if receipt["args"] != ["20" + self.pin, "20" + job["id"]]:
                    continue
                check(
                    receipt["success"]
                    and receipt["function"] == "refund"
                    and native19.short(receipt["module"].split("::")[0])
                    == self.a["publisher"]
                    and receipt["module"].endswith("::lot")
                )
                state = decode(receipt["market"])
                check(job in state["jobs"] and state["pin"] == self.pin)
                record(
                    "timeout-proof", job=job["id"], hash=h, version=receipt["version"]
                )
                self.checked.add(job["id"])
                return
            end = start
            if not end:
                break
        raise ValueError("no certified timeout")

    def succession(self, m):
        for prime, backup in NOMINEES.items():
            if self.name not in ("steward", backup):
                continue
            p = next(p for p in m["people"] if p["id"] == self.a[prime])
            check(p["confirmed"] and p["successor"] == self.a[backup])
            if p["generation"] == 2:
                if self.name == backup:
                    check(p["controller"] == self.a[self.name])
                    return self.serve_as_successor(m)
                continue
            job = interruption(m, p["id"])
            if job and p["recovering"] == (self.name == "steward"):
                self.certify(job)
                self.send(self.name, "rotate", p["id"])
                return True
        return False

    def serve_as_successor(self, m):
        # New workers consent in their own wallets. Old grants are never
        # re-used. Reconstruct even a partially completed handshake.
        for seller in SHOPS:
            if not any(p["id"] == self.a[seller] and p["joined"] for p in m["people"]):
                continue
            key = self.name + "-" + seller
            g = next((g for g in m["grants"] if g["agent"] == self.a[key]), None)
            args = (self.id, self.a[key], self.a[seller], LIMIT, self.c["until"])
            if not g:
                self.send(self.name, "grant", *args)
                return True
            check(
                g["root"] == self.id
                and g["supplier"] == self.a[seller]
                and g["generation"] == 2
                and not g["revoked"]
            )
            if not g["accepted"]:
                self.send(key, "grant", *args)
                return True
        return super().service(m)

    def offerable(self, supplier, jobs):
        return super().offerable(supplier, jobs) and not any(
            j["supplier"] == supplier["id"] and j["state"] == 5 and not j["review"]
            for j in jobs
        )

    def service(self, m):
        if self.name in (*BACKUPS, "steward"):
            return self.succession(m)
        if self.c["kind"] == "dispute" and self.name in PRIMES:
            for j in m["jobs"]:
                if (
                    j["lot"] == 0
                    and j["state"] == 1
                    and j["stage"] == 1
                    and j["supplier"] == self.id
                    and j["owner"] == self.a[CLIENTS[0]]
                ):
                    # Fault-only fixture. Deliver a bad blank within the ABI.
                    self.send(self.name, "deliver", j["id"], 0, 0)
                    return True
        return super().service(m)

    def keep(self, m):
        if self.c["kind"] == "dispute" and any(j["state"] == 3 for j in m["jobs"]):
            # Give the other order a finite opportunity to progress while held.
            time.sleep(10)
            m = self.state()
        super().keep(m)


if __name__ == "__main__":
    actor = Participant()
    check(sys.argv[1:] in (["admit"], ["arrival"], ["grants"], ["operate"]))
    getattr(actor, sys.argv[1])()
