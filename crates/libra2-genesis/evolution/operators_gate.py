"""Offline enrollment conformance for version 090. No network or economic signer."""

import copy
import hashlib
import json
import secrets
import sys, tempfile, subprocess
from pathlib import Path

from nacl.exceptions import BadSignatureError
from nacl.signing import SigningKey, VerifyKey

HERE = Path(__file__).resolve().parent
ROLES = {
    "validator": tuple("V" + str(i) for i in range(7)),
    "enterprise-member": ("owner2", "issuer", "clock"),
    "resource-owner": ("owner3", "owner4"),
    "witness": ("plant", "custody"),
    "auditor": ("audit",),
    "customer": ("owner0", "owner1"),
}
DUTIES = {
    "validator": "One fixed seat. Preserve ledger and commit proofs.",
    "enterprise-member": "Bind consent to the charter, exact operation and spending cap.",
    "resource-owner": "Enforce the calendar and permit generation before starting work.",
    "witness": "Keep an independent execution journal and attest only observed effects.",
    "auditor": "Read-only. Replay history from an independently retained checkpoint.",
    "customer": "Validate delivery and retain one durable application per permit.",
}
DOMAIN = "LIBRA2/090/offline-qualification"


def require(value, reason):
    if not value:
        raise ValueError(reason)


def canonical(x):
    return json.dumps(
        x, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def h(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def measurement():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def validkey(k):
    require(
        type(k) is str and len(k) == 64 and bytes.fromhex(k).hex() == k and int(k, 16),
        "key",
    )
    return k


def profile(role, participant):
    require(role in ROLES and participant in ROLES[role], "not a seat")
    return {
        "protocol": DOMAIN,
        "role": role,
        "participant": participant,
        "duty": DUTIES[role],
        "template": h([DOMAIN, ROLES, measurement()]),
        "chain": 4,
        "enabled": False,
        "transport": {
            "protocol": "mTLS",
            "endpoint": None,
            "peer_ca": None,
            "san": "urn:libra2:090:" + participant,
            "require": "independently certified endpoint and separate transport key",
        },
        "binding": {
            "deployment": None,
            "genesis": None,
            "waypoint": None,
            "charter": None,
        },
        "enrollment": {
            "seat": int(participant[1:]) if role == "validator" else None,
            "validator_count": 7,
            "required_validators": 5,
            "voting_grant": 0,
            "custody": "Generate locally. Never import credentials.",
            "root": None,
            "measurement": measurement(),
            "max_age_seconds": 30,
        },
        "operations": {
            "rotate": "registrar, current owner, successor and new transport",
            "revoke": "registrar signed, terminal for this identity",
            "recovery": "external checkpoint and complete evidence replay",
            "retention": "append-only, independently archived for unresolved claims",
        },
    }


def pinned(value, role, participant):
    require(
        canonical(value) == canonical(profile(role, participant)), "profile mismatch"
    )


def strict_admission(value, role, participant, evidence):
    """No positive path until an independent trust root and appraiser are provisioned."""
    pinned(value, role, participant)
    require(evidence is not None, "missing assurance")
    raise ValueError("no independent appraiser or transport authority")


def pub(k):
    return bytes(k.verify_key).hex()


def payload(kind, body):
    return canonical([DOMAIN, kind, body])


def signature(k, kind, body):
    return k.sign(payload(kind, body)).signature.hex()


def authenticate(key, kind, body, proof):
    try:
        VerifyKey(bytes.fromhex(validkey(key))).verify(
            payload(kind, body), bytes.fromhex(proof)
        )
    except (BadSignatureError, TypeError, ValueError) as exc:
        raise ValueError("bad " + kind + " proof") from exc


class SoftwareTrial:
    """Test-only reference machine, incapable of releasing an operational credential."""

    def __init__(self, expected, anchor, registrar):
        self.expected = expected
        self.anchor = anchor
        self.registrar = validkey(registrar)
        self.current = None
        self.used = set()
        self.retired_keys = {self.registrar}
        self.revoked = False
        self.head = h([DOMAIN, expected, anchor, registrar])
        self.generation = 0

    def event(self, action, owner, transport, challenge, issued):
        return dict(
            action=action,
            generation=self.generation + 1,
            parent=self.head,
            profile=h(self.expected),
            binding=h(self.anchor),
            participant=self.expected["participant"],
            role=self.expected["role"],
            measurement=measurement(),
            owner=owner,
            transport=transport,
            challenge=challenge,
            issued=issued,
            mode="SOFTWARE_TEST",
        )

    def record(self, entry, challenge, now):
        require(not self.revoked, "terminal")
        require(
            type(entry) is dict and set(entry) == {"statement", "proofs"}, "envelope"
        )
        claim, proofs = entry["statement"], entry["proofs"]
        require(type(claim) is dict and type(proofs) is dict, "record")
        action = claim.get("action")
        require(
            action in (("rotate", "revoke") if self.current else ("admit",)),
            "operation",
        )
        issued = claim.get("issued")
        require(
            type(now) is int and type(issued) is int and 0 <= now - issued < 30, "stale"
        )
        require(validkey(challenge) not in self.used, "replay")
        owner, transport = validkey(claim.get("owner")), validkey(
            claim.get("transport")
        )
        expected = self.event(action, owner, transport, challenge, issued)
        require(canonical(claim) == canonical(expected), "binding")
        signers = {"registrar": self.registrar}
        if action == "revoke":
            require((owner, transport) == self.current, "wrong revocation subject")
        else:
            require(
                owner != transport
                and not self.retired_keys.intersection((owner, transport)),
                "reused keys",
            )
            signers.update(owner=owner, transport=transport)
            if self.current:
                signers["outgoing"] = self.current[0]
        require(set(proofs) == set(signers), "incomplete or excess approvals")
        for kind, key in signers.items():
            authenticate(key, kind, expected, proofs[kind])
        self.used.add(challenge)
        self.retired_keys.update((owner, transport))
        self.head = h(entry)
        self.generation += 1
        self.revoked = action == "revoke"
        self.current = None if self.revoked else (owner, transport)

    def recover(self, log, pin):
        # The checkpoint must come from a separately retained, authenticated source.
        for entry, nonce, observed in log:
            self.record(entry, nonce, observed)
        require(self.head == pin, "lost evidence")


def reject(fn):
    try:
        fn()
    except ValueError as err:
        return str(err)
    raise RuntimeError("expected refusal")


def restored(snapshot):
    target = SoftwareTrial(snapshot["cfg"], snapshot["anchor"], snapshot["registrar"])
    target.recover(snapshot["log"], snapshot["checkpoint"])
    require(
        target.revoked and not target.current and target.generation == 3,
        "incomplete restart",
    )
    return target.head


def partition(cfg, anchor, public, log, head, refused):
    # One witness retains the full journal. Its isolated peer misses the final
    # two records. A separately held signed head prevents accepting the prefix.
    attestor = SigningKey.generate()
    checkpoint = [h(cfg), h(anchor), public, head]
    proof = signature(attestor, "checkpoint", checkpoint)
    authenticate(pub(attestor), "checkpoint", checkpoint, proof)
    with tempfile.TemporaryDirectory() as tmp:
        complete = Path(tmp) / "observer.audit"
        lagging = Path(tmp) / "isolated.audit"
        complete.write_bytes(canonical(log))
        lagging.write_bytes(canonical(log[:1]))
        snapshot = dict(
            cfg=cfg,
            anchor=anchor,
            registrar=public,
            checkpoint=head,
            log=json.loads(lagging.read_bytes()),
        )
        refused["isolated prefix"] = reject(lambda: restored(snapshot))
        refused["untrusted checkpoint"] = reject(
            lambda: authenticate(public, "checkpoint", checkpoint, proof)
        )
        refused["amended checkpoint"] = reject(
            lambda: authenticate(
                pub(attestor),
                "checkpoint",
                [h(cfg), h(anchor), public, h(log[0][0])],
                proof,
            )
        )
        observed = json.loads(complete.read_bytes())
        require(snapshot["log"] == observed[:1], "fork")
        snapshot["log"] += observed[1:]
        lagging.write_bytes(canonical(snapshot["log"]))
        # Start a fresh interpreter from public records alone.
        result = subprocess.check_output(
            [
                sys.executable,
                "-I",
                "-B",
                str(Path(__file__).resolve()),
                "--trial-restart",
            ],
            input=canonical(snapshot),
            timeout=10,
        )
        require(
            result.decode().strip() == head
            and complete.read_bytes() == lagging.read_bytes(),
            "recovery",
        )
    return dict(
        disconnected_at=1,
        caught_up=3,
        retained=2,
        process_restart=True,
        evidence="signed local checkpoint and two temporary files",
    )


def conformance(cfg, role, participant):
    pinned(cfg, role, participant)
    anchor = {k: h([DOMAIN, "disposable", k]) for k in cfg["binding"]}
    registrar = SigningKey.generate()
    store = lambda: SoftwareTrial(cfg, anchor, pub(registrar))
    trial = store()
    log = []
    refused = {}
    current = None
    for num, op in enumerate(("admit", "rotate", "revoke")):
        owner, transport = (
            current
            if op == "revoke"
            else (SigningKey.generate(), SigningKey.generate())
        )
        now = 100 + num
        challenge = secrets.token_hex(32)
        message = trial.event(op, pub(owner), pub(transport), challenge, now)
        signers = {"registrar": registrar}
        if op != "revoke":
            signers.update(owner=owner, transport=transport)
            if current:
                signers["outgoing"] = current[0]

        def signed(claim):
            return dict(
                statement=claim,
                proofs={k: signature(v, k, claim) for k, v in signers.items()},
            )

        entry = signed(message)
        if op == "admit":
            refused["missing"] = reject(
                lambda: strict_admission(cfg, role, participant, None)
            )
            refused["software"] = reject(
                lambda: strict_admission(cfg, role, participant, entry)
            )
            refused["enabled"] = reject(
                lambda: strict_admission(
                    dict(cfg, enabled=True), role, participant, entry
                )
            )
            for k, v in {
                "generation": 2,
                "participant": "foreign",
                "role": "owner",
                "profile": "0" * 64,
                "binding": "0" * 64,
                "measurement": "0" * 64,
                "parent": "0" * 64,
                "mode": "STRICT",
                "issued": now - 30,
                "challenge": "f" * 64,
                "transport": pub(owner),
            }.items():
                refused[k] = reject(
                    lambda: trial.record(
                        signed(dict(message, **{k: v})), challenge, now
                    )
                )
            wrong = copy.deepcopy(entry)
            wrong["proofs"]["registrar"] = signature(
                SigningKey.generate(), "registrar", message
            )
            refused["untrusted registrar"] = reject(
                lambda: trial.record(wrong, challenge, now)
            )
            wrong = copy.deepcopy(entry)
            wrong["proofs"]["transport"] = wrong["proofs"]["owner"]
            refused["wrong transport"] = reject(
                lambda: trial.record(wrong, challenge, now)
            )
        if op == "rotate":
            wrong = copy.deepcopy(entry)
            del wrong["proofs"]["outgoing"]
            refused["forced rotation"] = reject(
                lambda: trial.record(wrong, challenge, now)
            )
            reused = signed(dict(message, owner=pub(current[0])))
            refused["recycled signer"] = reject(
                lambda: trial.record(reused, challenge, now)
            )
            replay = log[0][1]
            refused["challenge replay"] = reject(
                lambda: trial.record(
                    signed(dict(message, challenge=replay)), replay, now
                )
            )
        trial.record(entry, challenge, now)
        log.append([entry, challenge, now])
        current = (owner, transport)
    recovered = store()
    recovered.recover(log, trial.head)
    require(
        recovered.revoked and recovered.generation == 3 and recovered.current is None,
        "recovery",
    )
    refused["reactivation"] = reject(lambda: recovered.record(*log[0]))
    refused["truncation"] = reject(lambda: store().recover(log[:-1], trial.head))
    refused["reordering"] = reject(lambda: store().recover(log[::-1], trial.head))
    return dict(
        role=role,
        participant=participant,
        partition=partition(cfg, anchor, pub(registrar), log, trial.head, refused),
        refusals=refused,
        rotated=True,
        revoked=True,
        replay=True,
        strict="BLOCKED",
        enabled=False,
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["--trial-restart"]:
        print(restored(json.loads(sys.stdin.buffer.read(65536))))
        raise SystemExit(0)
    if len(sys.argv) != 4 or sys.argv[1] != "--self-test":
        raise SystemExit("usage: operators_gate.py --self-test ROLE PARTICIPANT")
    cfg = json.loads((HERE / "profile.json").read_bytes())
    print(json.dumps(conformance(cfg, sys.argv[2], sys.argv[3]), sort_keys=True))
