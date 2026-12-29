"""Cross-check the public ALink wire fixtures. Native examples are never submitted."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from alink import __version__, wallet
from alink.__main__ import LIMIT, reply
from alink.codec import canonical, decode
from alink.service import initialize, Service
from client import Client

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "docs/request.schema.json").read_text(encoding="utf-8"))
V = decode((ROOT / "docs/vectors.json").read_bytes())


def wire(value):
    # Independently serialize the examples using the Python standard library.
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


class WireVectors(unittest.TestCase):
    def test_methods_and_wire_format(self):
        self.assertEqual(V["version"], __version__)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "sandbox"
            initialize(root)
            # Enable discovery flags only. Do not access the network.
            advertised = Service(root, node=True, relay=True, verifier=True).call("link.discover", {})
        methods = set(advertised["methods"])
        self.assertEqual(methods, {q["method"] for q in V["requests"]})
        self.assertEqual(set(advertised["proof_required"]),
                         {q["method"] for q in V["requests"] if "proof" in q.get("params", {})})
        schema_methods = []
        for branch in SCHEMA["oneOf"]:
            m = branch["properties"]["method"]
            schema_methods.extend(m.get("enum", [m.get("const")]))
        self.assertCountEqual(schema_methods, methods)
        self.assertEqual(len(V["requests"]), len({q["id"] for q in V["requests"]}))
        for q in V["requests"]:
            line = wire(q) + b"\n"
            self.assertEqual(line, canonical(q) + b"\n")
            self.assertLessEqual(len(line), LIMIT)
            self.assertEqual(decode(line), q)
        self.assertEqual(hashlib.sha256(wire(V["requests"])).hexdigest(), V["requests_sha256"])

    def test_offline_proofs_and_receipt(self):
        trust = V["trust"]
        self.assertEqual(wallet.deployment(trust), V["deployment"])
        for q in V["requests"]:
            args = q.get("params", {}).copy()
            proof = args.pop("proof", None)
            if proof:
                wallet.authenticate(trust, proof["actor"], q["method"], args, proof, V["now"])
                with self.assertRaises(ValueError):
                    wallet.authenticate(trust, proof["actor"], q["method"], args, proof,
                                        proof["expires"])
        audited = wallet.audit(trust, [V["lab_receipt"]])
        self.assertEqual({**audited, "supply": sum(audited["balances"].values()),
                          "pending": None, "native_finality": False}, V["lab_audit"])

    def test_rebind_lab_requests_to_fresh_python_client(self):
        # Never replay old signatures. Derive fresh intent IDs and authorizations.
        old = V["lab_receipt"]["statement"]["intent_id"]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "new"
            initialize(root)
            trust = decode((root / "trust.json").read_bytes())
            with Client(root) as app:
                selected = None
                for q in V["requests"]:
                    op = q["method"]
                    if op.startswith("native."):
                        continue
                    args = q.get("params", {}).copy()
                    proof = args.pop("proof", None)
                    if "intent_id" in args:
                        args["intent_id"] = selected
                    if proof:
                        actor = proof["actor"]
                        args = wallet.prove(root / "agents" / (actor + ".key"), trust, actor, op, args)
                    result = app.call(op, args)
                    if op == "intent.prepare":
                        selected = result["intent_id"]
                        self.assertNotEqual(selected, old)
                    if op == "receipt.verify":
                        self.assertTrue(result["valid"])
                    if op == "ledger.audit":
                        self.assertEqual(result["balances"], V["lab_audit"]["balances"])
                        self.assertEqual(result["height"], 1)
                        self.assertFalse(result["native_finality"])

    def test_bad_vectors_rejected_by_gateway(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "new"
            initialize(root)
            svc = Service(root)
            for q in V["schema_rejections"]:
                with self.subTest(method=q["method"]):
                    self.assertIn("error", reply(svc, wire(q)))
            self.assertEqual(svc.call("ledger.audit", {})["height"], 0)

    @unittest.skipUnless(shutil.which("node"), "Node.js unavailable")
    def test_independent_node_wire_and_proofs(self):
        js = """
            import { canonical, verifyLabCertificate } from './examples/agent.mjs'
            import { createHash, createPublicKey, verify } from 'node:crypto'
            import { readFileSync } from 'node:fs'
            import assert from 'node:assert/strict'
            const v = JSON.parse(readFileSync('docs/vectors.json', 'utf8'))
            const hash = x => createHash('sha256').update(canonical(x)).digest('hex')
            assert.equal(hash(v.requests), v.requests_sha256)
            assert.equal(hash(['ALink/deployment/v1', v.trust]), v.deployment)
            for (const {method, params} of v.requests) {
              const {proof, ...args} = params || {}
              if (!proof) continue
              const {actor, expires, signature} = proof
              const x = Buffer.from(v.trust.agents[actor], 'hex').toString('base64url')
              const key = createPublicKey({format:'jwk', key:{kty:'OKP', crv:'Ed25519', x}})
              const msg = ['ALink/proof/v1', v.deployment, actor, method, args, expires]
              assert(verify(null, Buffer.from(canonical(msg)), key, Buffer.from(signature, 'hex')))
            }
            const {statement, certificate} = v.lab_receipt
            assert(verifyLabCertificate(v.trust.committee, statement, certificate))
        """
        subprocess.run(["node", "--input-type=module", "-e", js],
                       cwd=ROOT, timeout=10, check=True)


if __name__ == "__main__":
    unittest.main()
