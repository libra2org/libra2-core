"""Native X wallet acceptance drill. Never accept user-selected signing payloads."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import shutil
import time

from campaign import wallet
from chain import BIN, L, Chain, put, sandbox, sp
from services import compute, demand, digest, verify


def run():
    c = Chain("fixed")
    rejected = []
    buyer = c.d / "owner0"
    watch = c.out
    providers = {i: c.d / f"owner{i}" for i in (1, 2)}

    def deny(label, *args, **kwargs):
        try:
            wallet(c, *args, **kwargs)
        except ValueError as e:
            if "Error:" not in str(e):
                raise
            rejected.append(label)
            return
        raise AssertionError("accepted " + label)

    def order(n, provider, ttl=240):
        job = demand(n)
        artifact = compute("layout", job)
        assert verify("layout", job, artifact)
        return dict(id=digest([c.pin, n]), provider=provider, service="layout",
                    artifact=digest([job, artifact]), amount=900000, ttl=ttl,
                    value=30000000)

    def ticket(n, provider, ttl=240):
        args = order(n, provider, ttl)
        record = wallet(c, "offer", data=args, wait=5)
        assert record["tx_hash"] is None
        dest = providers[provider]
        permit = dest / (record["id"] + ".permit")
        shutil.copyfile(buyer / permit.name, permit)
        authorized = wallet(c, "sponsor", str(permit), at=dest, wait=5)
        assert authorized["id"] == record["id"] and authorized["payer"] == provider
        # Losing the acknowledgement must never buy a second fee envelope.
        assert wallet(c, "sponsor", str(permit), at=dest) == authorized
        return authorized

    def relay(auth):
        # The recovery role receives signed bytes, never a signer or raw key.
        name = auth["id"] + ".bcs"
        folder = c.d / "relay"
        shutil.copyfile(providers[auth["payer"]] / name, folder / name)
        sent = wallet(c, "relay", str(folder / name), at=folder)
        assert sent["tx_hash"] == auth["tx_hash"]
        return sent

    try:
        c.setup()
        c.pins(c.d / "relay")
        assert wallet(c, "init")["balance"] == 10_000_000_000
        deny("initialization replay", "init")
        first = order(1, 1)
        for key, value in (("provider", 0), ("service", "override"), ("ttl", 241),
                           ("amount", 10_000_001), ("value", 100), ("delegate", 1)):
            deny(key, "offer", data={**first, key: value})
        a = ticket(1, 1)
        b = ticket(2, 2)
        deny("conflicting terms", "offer", data={**first, "amount": 10})
        deny("wrong sponsor", "sponsor", str(providers[1] / (a["id"] + ".permit")),
             at=providers[2])
        assert a["sequence"] == b["sequence"] == 0
        # Both transactions have separate gas accounts and native sequences.
        # The common vault is intentionally serialized by Move execution.
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(relay, (a, b)))
        results = []
        for r in (b, a):
            proof = wallet(c, "verify", c.pin, c.waypoint, r["tx_hash"], r["id"],
                           at=watch, wait=30)
            adopted = wallet(c, "adopt", r["id"], r["tx_hash"])
            assert proof["version"] == adopted["version"]
            assert proof["principal"] == 1_050_000
            results.append(proof)
        assert len({r["payer"] for r in results}) == 2
        assert wallet(c, "status")["gas"] == 0
        # A second sender using the same economic authorization pays gas,
        # but the spent table prevents a second transfer at a different hash.
        tx = wallet(c, "retry", a["id"])
        assert tx["tx_hash"] != a["tx_hash"]
        duplicate = wallet(c, "charge", tx["tx_hash"], wait=25)
        assert not duplicate["success"] and "code: 15," in duplicate["execution"]
        assert wallet(c, "charge", tx["tx_hash"])["gas"] == duplicate["gas"]
        assert wallet(c, "status")["gas"] == duplicate["gas"]

        # Even the original payer cannot spend a previously valid permission
        # after a different, committed credential version becomes authoritative.
        old = ticket(3, 1, 14)
        revoked = wallet(c, "revoke")
        assert revoked["wallet"]["state"] == "REVOKED"
        deny("inactive key", "sign", data=order(4, 2))
        relay(old)
        stale = wallet(c, "attest", old["tx_hash"], at=watch, wait=25)
        assert not stale["success"] and "code: 9," in stale["execution"]
        assert wallet(c, "rotate")["wallet"]["generation"] == 3
        deny("outstanding mandate", "retire")
        # A fresh transaction goes through despite the unresolved old claim.
        q = wallet(c, "sign", data=order(4, 2))
        wallet(c, "submit", q["id"])
        settled = wallet(c, "reconcile", q["id"], wait=25)
        assert settled["generation"] == 3 and settled["authorizer"] != results[0]["authorizer"]
        assert wallet(c, "status")["pending"] == [old["id"]]
        deadline = wallet(c, "status", old["id"])["expiry"]
        c.until(lambda: wallet(c, "clock", wait=3)["timestamp_secs"] >= deadline, 30)
        wallet(c, "cancel", old["id"])
        expiry = wallet(c, "reconcile", old["id"], wait=30)
        assert expiry["status"] == "EXPIRED" and expiry["principal"] == 0
        retirement = wallet(c, "retire")
        deny("irreversible retirement", "rotate")
        summary = wallet(c, "status")
        assert summary["state"] == "RETIRED" and summary["reserved"] == 0
        c.until(lambda: min(c.versions()) > retirement["receipt"]["version"])

        # Recheck an older authorization after later writes from other payers.
        selectors = [c.pin, c.waypoint, a["tx_hash"], a["id"]]
        recovered = wallet(c, "verify", *selectors, at=watch, wait=5)
        proof = watch / (a["tx_hash"] + ".proof")
        saved = proof.read_bytes()
        proof.write_bytes(saved[:-1])
        try:
            deny("truncated proof", "offline", *selectors, at=watch)
        finally:
            proof.write_bytes(saved)
        deny("wrong intent", "offline", *selectors[:-1], b["id"], at=watch)
        deny("wrong deployment", "offline", "00" * 32, *selectors[1:], at=watch)
        assert wallet(c, "offline", *selectors, at=watch)["version"] == recovered["version"]
        put(watch / "wallet-checks.json",
            dict(denied=rejected, stale=stale, duplicate=duplicate, payments=results + [settled],
                 expiry=expiry, local=summary))
    finally:
        c.close()
    # Only the certified ledger directories and deployment pins are readable
    # by the auditor. No node configs, private identities or wallet records.
    auditor = (c.d / "audit.sb")
    rule = (L / "offline.sb").read_text() + '\n(deny file-read-data file-write* (subpath "/Users"))\n'
    paths = [BIN / "agent-wallet", c.d / "pin.json", c.d / "deployment.json"]
    paths += [c.d / "nodes" / str(i) / "db" for i in range(7)]
    for path in paths:
        if '"' in str(path) or "\n" in str(path):
            raise ValueError("unsafe policy path")
        rule += f'(allow file-read-data (subpath "{path.resolve()}"))\n'
    auditor.write_text(rule)
    assert sp.run(sandbox(auditor, "/bin/cat", buyer / "keys"), capture_output=True).returncode
    raw = sp.run(sandbox(auditor, BIN / "agent-wallet", "audit", c.d, c.pin, c.waypoint),
                 stdout=sp.PIPE, timeout=180, check=True)
    audit = json.loads(raw.stdout.splitlines()[-1])
    assert len(audit["tips"]) == 7
    history = audit["history"]
    assert history["unique_ids"] == 4 and history["sequences"] == [6, 2, 1]
    assert history["gas"][0] == summary["gas"] and history["vault"] == summary["balance"]
    put(watch / "wallet-audit.json", audit)
    print(c.name, "verified", history["sequences"], history["gas"], flush=True)


if __name__ == "__main__":
    run()
