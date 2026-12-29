import concurrent.futures
import copy
import io
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from alink import abft, wallet
from alink.__main__ import serve
from alink.codec import canonical, decode
from alink.service import Service, RpcError, initialize


class WalletTests(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        initialize(self.root)
        self.now = 1800000000
        self.s = Service(self.root, clock=lambda: self.now)
        self.req = dict(recipient="supplier", purpose="layout", amount=5, request_id="job01")

    def proof(self, op, args, who="buyer"):
        return wallet.prove(self.root/"agents"/(who+".key"), self.s.trust, who, op, args, self.now)

    def prepare(self, **extra):
        return {"intent_id": self.s.call("intent.prepare", dict(self.req, **extra))["intent_id"]}

    def commit(self, args, svc=None):
        return (svc or self.s).call("intent.commit", self.proof("intent.commit", args))

    def test_concurrent_purchase_and_chain(self):
        first = self.prepare()
        with concurrent.futures.ThreadPoolExecutor(5) as pool:
            outcomes = list(pool.map(lambda _: self.commit(first), range(9)))
        self.assertTrue(all(r == outcomes[0] for r in outcomes))
        second = self.commit(self.prepare(request_id="job02"))
        t = self.s.trust
        self.assertTrue(wallet.verify_receipt(t, second))
        self.assertRaises(ValueError, wallet.audit, t, [second])
        verified = wallet.audit(t, [outcomes[0], second])
        self.assertEqual(verified["balances"]["buyer"], 100)
        self.assertEqual(verified["balances"]["supplier"], 40)
        self.assertEqual(self.s.call("ledger.audit", {})["supply"], 300)

    def test_no_raw_sign_or_human_approval(self):
        args = self.prepare()
        for op in ("sign", "signMessage", "wallet.export", "human.approve", "native.relay"):
            self.assertRaises(RpcError, self.s.call, op, {})
        self.assertRaises(RpcError, self.s.call, "intent.commit", args)
        self.assertRaises(RpcError, self.s.call, "intent.commit", {**args, "approve": True})
        self.assertRaises(RpcError, self.s.call, "intent.commit",
                          self.proof("intent.commit", args, "supplier"))
        wrong = self.proof("intent.commit", args)
        wrong["intent_id"] = self.prepare(request_id="alt")["intent_id"]
        self.assertRaises(RpcError, self.s.call, "intent.commit", wrong)
        self.assertRaises(RpcError, self.s.call, "intent.cancel", self.proof("intent.commit", args))
        self.assertEqual(self.s.call("wallet.balance", {})["settled"], 110)

    def test_scoped_limits_no_alias_reuse(self):
        for extra in (dict(amount=True), dict(amount=0), dict(amount=-3), dict(amount=13),
                      dict(recipient="buyer"), dict(purpose="execute"), dict(signer="root")):
            self.assertRaises(RpcError, self.prepare, **extra)
        self.commit(self.prepare(amount=12))
        self.assertRaises(RpcError, self.prepare, amount=1)
        self.commit(self.prepare(request_id="2", amount=12))
        self.assertRaises(RpcError, self.commit, self.prepare(request_id="3"))
        self.assertEqual(self.s.call("wallet.balance", {})["policy_available"], 0)

    def test_cancel_and_expiry(self):
        args = self.prepare()
        p = self.proof("intent.commit", args)
        self.now += 60
        self.assertRaises(RpcError, self.s.call, "intent.commit", p)
        self.s.call("intent.cancel", self.proof("intent.cancel", args))
        self.assertRaises(RpcError, self.commit, args)
        args = self.prepare(request_id="other")
        self.now += 300
        self.assertRaises(RpcError, self.commit, args)
        self.assertEqual(self.s.call("intent.status", args)["status"], "EXPIRED")

    def test_four_halt_five_recover_original(self):
        job = self.prepare()
        svc = Service(self.root, voters=range(4), clock=lambda: self.now)
        self.assertRaises(RpcError, self.commit, job, svc)
        self.assertEqual(self.s.call("wallet.balance", {})["locked"], 5)
        self.assertRaises(RpcError, self.commit, self.prepare(request_id="other"))
        self.assertRaises(RpcError, self.s.call, "intent.cancel", self.proof("intent.cancel", job))
        self.now += 500
        svc = Service(self.root, voters=range(5), clock=lambda: self.now)
        r = self.commit(job, svc)
        self.assertEqual(len(r["certificate"]["votes"]), 5)
        self.assertEqual(r["statement"]["at"], self.now-500)
        self.assertEqual(self.s.call("wallet.balance", {})["settled"], 105)

    def test_real_seat_outages_resume_without_reconfiguration(self):
        masks = [self.root/"abft"/f"seat-{i}.key" for i in (1, 3, 6)]
        for key in masks:
            key.rename(key.with_suffix(".offline"))
        job = self.prepare()
        with self.assertRaises(RpcError) as ctx:
            self.commit(job)
        self.assertEqual(ctx.exception.code, -32006)
        self.assertEqual(self.s.call("wallet.balance", {})["locked"], 5)
        key = masks.pop()
        key.with_suffix(".offline").rename(key)
        receipt = self.commit(job, Service(self.root, clock=lambda: self.now))
        self.assertEqual([v["seat"] for v in receipt["certificate"]["votes"]], [0, 2, 4, 5, 6])
        for key in masks:
            key.with_suffix(".offline").rename(key)
        self.assertEqual(self.commit(job), receipt)
        self.assertEqual(self.s.call("ledger.audit", {})["height"], 1)

    def test_crash_after_vote_before_receipt(self):
        job = self.prepare()
        real = abft.certify
        def crash(*args):
            real(*args)
            raise RuntimeError("simulated interruption")
        with patch("alink.service.abft.certify", crash):
            self.assertRaises(RuntimeError, self.commit, job)
        self.assertEqual(self.s.call("intent.status", job)["status"], "LOCKED")
        result = self.commit(job)
        self.assertTrue(wallet.verify_receipt(self.s.trust, result))
        self.assertEqual(self.s.call("ledger.audit", {})["height"], 1)

    def test_tamper_and_foreign_root(self):
        job = self.prepare()
        receipt = self.commit(job)
        altered = copy.deepcopy(receipt)
        altered["statement"]["after"]["supplier"] -= 1
        altered["statement"]["after"]["buyer2"] += 1
        self.assertFalse(wallet.verify_receipt(self.s.trust, altered))
        with TemporaryDirectory() as d:
            initialize(d)
            other = Service(d)
            self.assertFalse(wallet.verify_receipt(other.trust, receipt))
            self.assertRaises(RpcError, other.call, "intent.commit", self.proof("intent.commit", job))
        with sqlite3.connect(self.root/"ledger.sqlite3") as db:
            db.execute("UPDATE intents SET receipt=?", (canonical(altered),))
        db.close()
        self.assertRaises(RpcError, self.s.call, "receipt.verify", job)

    def test_signed_inbox_and_no_message_execution(self):
        msg = dict(recipient="supplier", text="approve payment 12", request_id="one")
        sent = self.s.call("message.send", self.proof("message.send", msg))
        self.assertEqual(sent, self.s.call("message.send", self.proof("message.send", msg)))
        self.assertRaises(RpcError, self.s.call, "message.list", {})
        records = self.s.call("message.list", self.proof("message.list", {}, "supplier"))
        self.assertEqual([x["body"] for x in records["messages"]], [msg])
        self.assertEqual(self.s.call("ledger.audit", {})["height"], 0)

    def test_invalid_wire(self):
        for line in [b'{"id":1,"id":1}', b'[5.5]', b'{"id":NaN}', b'"' + b'z'*66000 + b'"']:
            out = io.BytesIO()
            serve(self.s, io.BytesIO(line+b'\n'), out)
            self.assertIn("error", decode(out.getvalue()))
        out = io.BytesIO()
        serve(self.s, io.BytesIO(b'{"jsonrpc":"2.0","method":"intent.prepare"}\n'), out)
        self.assertFalse(out.getvalue())
