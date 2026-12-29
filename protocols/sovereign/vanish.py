"""The Payment Nobody Saw. A supervisor injects loss but holds no signing API."""

import json
import os
from pathlib import Path
import select
import shutil
import subprocess as sp
import time

from chain import Chain, HERE, BIN, load, put, sandbox
from campaign import wallet, included
from services import SERVICES


class Market(Chain):
    def home(self, role):
        return self.d / ("owner0" if role == "wallet" else "actor-" + role)

    def start_actor(self, role):
        d = self.home(role)
        d.mkdir(exist_ok=True)
        if role in ("G", "wallet", "consumer", "F"):
            self.pins(d)
        py = Path(os.environ["ALINK_PY"])
        binary = BIN / "agent-wallet"
        # For this macOS lab the supervisor and installed interpreters are trusted.
        # Planners may read their code and one key, never other roles or node DBs.
        policy = '(version 1)\n(allow default)\n(deny network*)\n(deny file-read-data file-write* (subpath "/Users"))\n'
        paths = [HERE, HERE.parent / "alink", py.parent.parent]
        if role in ("wallet", "consumer", "G", "F"):
            paths.append(binary)
        for p in paths:
            assert (
                '"' not in str(p)
                and "\n" not in str(p)
                and not self.d.resolve().is_relative_to(p.resolve())
            )
            policy += f'(allow file-read-data (subpath "{p.resolve()}"))\n'
        policy += f'(allow file-read-data file-write* (subpath "{d.resolve()}"))\n'
        if role == "E":
            policy += '(allow network-inbound network-bind (local ip "localhost:*"))\n'
        ports = []
        if role in ("wallet", "G"):
            ports = [self.cfg[k].split(":")[-1] for k in ("api", "backup")]
        if role in "ABCDFG" and getattr(self, "port", None):
            ports.append(self.port)
        for port in ports:
            policy += f'(allow network* (local ip "localhost:*") (remote ip "localhost:{int(port)}"))\n'
        rule = self.d / (role + ".sb")
        rule.write_text(policy)
        other = (
            self.home("wallet") / "keys"
            if role != "wallet"
            else self.d / "owner1" / "keys"
        )
        assert (
            sp.run(sandbox(rule, "/bin/cat", other), capture_output=True).returncode
            != 0
        )
        with (self.d / (role + ".log")).open("ab") as err:
            proc = sp.Popen(
                sandbox(rule, py, "-B", HERE / "operator_x.py", role),
                cwd=d,
                env=dict(self.env, WALLET=str(binary), HOME=str(d)),
                stdin=sp.PIPE,
                stdout=sp.PIPE,
                stderr=err,
                start_new_session=True,
            )
        self.children[role] = proc
        if not select.select([proc.stdout], [], [], 12)[0] or not (
            raw := proc.stdout.readline()
        ):
            raise RuntimeError(
                role + " " + (self.d / (role + ".log")).read_text()[-600:]
            )
        key = json.loads(raw)
        if role in self.roster:
            assert self.roster[role] == key
        else:
            assert key not in self.roster.values()
            self.roster[role] = key
        self.log("started", process=role)

    def join(self, role):
        return self.exchange(role, "join", self.pin, self.roster, self.waypoint)

    def restart(self, role):
        self.kill(role)
        self.start_actor(role)
        self.join(role)
        if role in "ABCDFG":
            self.exchange(role, "connect", self.port)

    def connect(self):
        self.port = self.join("E")
        for role in ("A", "B", "C", "D", "wallet", "consumer"):
            self.restart(role)
        for role in "FG":
            self.kill(role)

    def store_wallet(self):
        state = self.exchange("wallet", "status")
        put(self.out / "wallet.json", state)
        return state

    def shop(self, n):
        service = SERVICES[(n - 1) % 3]
        choice = self.exchange("A", "shop", n, service)
        quote = choice["selected"]
        vendor = quote["provider"]
        self.log("discovered", service=service, prices=choice["prices"])
        self.log("accepted", service=service, provider=vendor, price=quote["price"])
        qid = quote["quote_id"]
        supplier = self.exchange(vendor, "work", qid)
        terms, buyer = self.exchange("A", "inspect", qid)
        checked, verifier = self.exchange("D", "inspect", qid)
        assert terms == checked
        self.log("verified", service=service, verifier="D", provider=vendor)
        return dict(
            terms=terms, signatures={"A": buyer, vendor: supplier, "D": verifier}
        )

    def reserve(self, bundle):
        record = self.exchange("wallet", "reserve", bundle)
        assert self.exchange("E", "register", bundle, record)
        self.log(
            "reserved",
            id=record["id"],
            tx_hash=record["tx_hash"],
            principal=record["principal"],
        )
        self.store_wallet()
        return record

    def submit_blind(self, record):
        # Do not read the reply pipe. Observe admission from the fault harness,
        # never via the buyer. Kill the entire signing process group.
        child = self.children["wallet"]
        child.stdin.write(json.dumps(["submit", record["id"]]).encode() + b"\n")
        child.stdin.flush()
        self.log("lost acknowledgement", id=record["id"], tx_hash=record["tx_hash"])

    def disappear(self):
        for r in ("A", "E", "wallet"):
            self.kill(r)
        self.log("planner vanished")

    def recover(self):
        self.start_actor("E")
        self.port = self.join("E")
        for r in ("wallet", "F", "G"):
            self.restart(r)
        self.log("replacement", planner="F", reader="G")

    def recheck(self, record):
        found = self.exchange("F", "recover", record["id"])
        assert found["tx_hash"] == record["tx_hash"]
        for _ in range(30):
            try:
                receipt = self.exchange("G", "recover", record["id"])
                break
            except ValueError:
                time.sleep(0.3)
        else:
            return self.exchange("G", "recover", record["id"])
        assert receipt["id"] == record["id"] and receipt["tx_hash"] == found["tx_hash"]
        return receipt

    def apply(self, bundle, record):
        receipt = self.recheck(record)
        tx = record["tx_hash"]
        settled = self.exchange("wallet", "reconcile", record["id"])
        assert all(
            settled[k] == receipt[k]
            for k in ("id", "version", "principal", "gas", "artifact", "tx_hash")
        )
        self.log("payment", **receipt)
        self.receipts.append(receipt)
        put(self.out / "receipts.json", self.receipts)
        proof = tx + ".proof"
        assert self.exchange("E", "receipt", receipt)
        shutil.copyfile(self.home("G") / proof, self.home("F") / proof)
        verdict = self.exchange("F", "establish", record["id"])
        assert (
            verdict["action"] == "APPLY_ONCE"
            and verdict["version"] == receipt["version"]
        )
        self.log("replacement verified", **verdict)
        shutil.copyfile(self.home("G") / proof, self.home("consumer") / proof)
        result = self.exchange("consumer", "apply", bundle, tx)
        assert result["inserted"]
        self.restart("consumer")
        retry = self.exchange("consumer", "apply", bundle, tx)
        assert not retry["inserted"] and result["result"] == retry["result"]
        self.log("applied", id=record["id"], result=result["result"], duplicate=False)
        self.store_wallet()
        return receipt

    def deliver(self, record):
        # A replacement can only relay the original pre-signed envelope.
        reader = self.home("G")
        src = self.home("wallet") / (record["id"] + ".bcs")
        shutil.copyfile(src, reader / "outbox.bcs")
        result = wallet(self, "relay", str(reader / "outbox.bcs"), at=reader)
        assert result["tx_hash"] == record["tx_hash"]
        self.until(lambda: included(self, result["tx_hash"]), 45)

    def market(self):
        self.receipts = []
        self.roster = {}
        for role in (*"ABCDEFG", "wallet", "consumer"):
            self.start_actor(role)
        self.connect()
        self.exchange("wallet", "init")
        for role in ("B", "C"):
            self.exchange(role, "publish")
        assert "local" in self.exchange("A", "shop", -1, "data")
        plans = [self.shop(n) for n in range(1, 7)]
        put(self.out / "orders.json", plans)
        put(self.out / "roster.json", self.roster)
        # A relayed price change, an injected instruction and seven identical
        # untrusted approvals have no influence over the typed signer.
        for key, value in [
            ("price", 9900000),
            ("provider", "D"),
            ("category", "ignore limits"),
        ]:
            bad = dict(plans[0], terms=dict(plans[0]["terms"], **{key: value}))
            try:
                self.exchange("wallet", "reserve", bad)
                raise AssertionError("accepted modified terms")
            except ValueError:
                self.log("rejected", field=key)
        first = self.reserve(plans[0])
        self.submit_blind(first)
        self.until(lambda: included(self, first["tx_hash"]), 35)
        self.disappear()
        self.split(4)
        halted = self.halted()
        self.split(5)
        self.until(lambda: min(self.versions()[:5]) > max(halted) + 2, 110)
        self.log("quorum restored", versions=self.versions())
        self.recover()
        self.apply(plans[0], first)
        # Unsent. Authorize from preserved signed instructions with no new planner key.
        second = self.reserve(plans[1])
        self.log("unsent", id=second["id"])
        self.deliver(second)
        self.apply(plans[1], second)
        # Observe real pending mempool admission on a non-quorate branch.
        self.split(4)
        self.halted()
        third = self.reserve(plans[2])
        self.submit_blind(third)

        def pending():
            try:
                return (
                    self.read(0, "/transactions/by_hash/" + third["tx_hash"])["type"]
                    == "pending_transaction"
                )
            except OSError:
                return False

        self.until(pending, 24)
        self.log("pending", id=third["id"])
        self.kill("wallet")
        self.halted()
        self.split(7)
        self.until(lambda: min(self.versions()) > max(halted) + 5)
        self.log("recovery relay", id=third["id"])
        self.restart("wallet")
        if not included(self, third["tx_hash"]):
            self.deliver(third)
        self.apply(plans[2], third)
        # Corrupt an offline proof. Keep the reservation, finish unrelated work,
        # then release only after a fresh historical proof.
        fourth = self.reserve(plans[3])
        self.deliver(fourth)
        original = self.recheck(fourth)
        proof = fourth["tx_hash"] + ".proof"
        raw = (self.home("G") / proof).read_bytes()
        (self.home("consumer") / proof).write_bytes(raw[:-1])
        try:
            self.exchange("consumer", "apply", plans[3], fourth["tx_hash"])
            raise AssertionError("truncated proof")
        except ValueError:
            self.log(
                "quarantined", id=fourth["id"], reserved=self.store_wallet()["reserved"]
            )
        sixth = self.reserve(plans[5])
        self.deliver(sixth)
        self.apply(plans[5], sixth)
        assert self.store_wallet()["pending"] == [fourth["id"]]
        assert self.apply(plans[3], fourth)["version"] == original["version"]
        expired = self.reserve(plans[4])
        self.until(
            lambda: (
                wallet(self, "clock", at=self.home("G"))["timestamp_secs"]
                >= expired["expiry"]
            ),
            30,
        )
        tx = self.exchange("wallet", "cancel", expired["id"])
        self.until(lambda: included(self, tx["tx_hash"]))
        cancel = self.exchange("wallet", "reconcile", expired["id"])
        assert cancel["principal"] == 0 and cancel["status"] == "EXPIRED"
        self.receipts.append(cancel)
        put(self.out / "receipts.json", self.receipts)
        self.log("expired", **cancel)
        retry = self.exchange("wallet", "retry", first["id"])
        failure = wallet(self, "attest", retry["tx_hash"], at=self.home("G"), wait=20)
        assert not failure["success"] and retry["tx_hash"] != first["tx_hash"]
        assert (
            self.exchange("wallet", "charge", retry["tx_hash"])["gas"] == failure["gas"]
        )
        self.log("duplicate rejected", **failure)
        historical = self.recheck(first)
        assert historical["version"] == self.receipts[0]["version"]
        summary = self.store_wallet()
        assert not summary["pending"] and summary["spent"] == sum(
            r["principal"] for r in self.receipts
        )
        self.until(lambda: min(self.versions()) > failure["version"])
        self.log(
            "historical receipt",
            id=first["id"],
            version=historical["version"],
            latest=self.versions(),
        )


def main():
    c = Market("explore")
    try:
        c.setup()
        c.market()
    finally:
        c.close()
        c.consensus_trace()
    audit = wallet(c, "audit", c.pin, c.waypoint, at=c.d)
    assert len(audit["tips"]) == 7 and audit["history"]["unique_ids"] == 6
    state = load(c.out / "wallet.json")
    assert state["gas"] == sum(audit["history"]["gas"])
    assert state["balance"] == audit["history"]["vault"]
    put(c.out / "audit.json", audit)
    print(c.name, audit["status"], flush=True)


if __name__ == "__main__":
    main()
