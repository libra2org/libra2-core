"""Verifier interface for the private lab. No production trust roots are provisioned."""

from dataclasses import dataclass, asdict, replace
from wire import *


@dataclass(frozen=True)
class Evidence:
    deployment: str
    member: int
    generation: int
    role: str
    key: str
    measurement: str
    challenge: str
    issued: int
    runtime: str


class Appraiser:
    def __init__(self, *, test_issuer, measurements, revoked):
        self.test_issuer = test_issuer
        self.measurements = frozenset(measurements)
        self.revoked = set(revoked)
        self.used = set()

    def appraise(self, expected, evidence, signature, now, *, strict=True):
        if not evidence or not signature:
            return "missing"
        if strict:
            return "no independent root"
        if not valid(self.test_issuer, "test-evidence", asdict(evidence), signature):
            return "issuer"
        if evidence.challenge in self.used or not 0 <= now - evidence.issued < 30:
            return "stale"
        if evidence.runtime in self.revoked:
            return "revoked"
        if evidence.measurement not in self.measurements:
            return "measurement"
        if replace(evidence, issued=expected.issued) != expected:
            return "binding"
        self.used.add(evidence.challenge)
        return "lab only"


def negatives():
    issuer = SigningKey.generate()
    other = SigningKey.generate()
    profile = Appraiser(
        test_issuer=bytes(issuer.verify_key).hex(),
        measurements={"approved"},
        revoked={"disabled"},
    )
    expected = Evidence(
        "chain-a", 0, 1, "buyer", "key-a", "approved", "nonce-a", 100, "local"
    )
    cases = {
        "issuer": {},
        "missing": {},
        "wrong issuer": {},
        "expired": {"issued": 70},
        "future": {"issued": 101},
        "deployment": {"deployment": "chain-b"},
        "generation": {"generation": 0},
        "member": {"member": 1},
        "key": {"key": "key-b"},
        "role": {"role": "worker"},
        "challenge": {"challenge": "nonce-b"},
        "revoked": {"runtime": "disabled"},
        "measurement": {"measurement": "modified"},
    }
    results = {}
    for name, change in cases.items():
        e = replace(expected, **change)
        proof = sign(
            other if name == "wrong issuer" else issuer, "test-evidence", asdict(e)
        )
        args = (expected, e if name != "missing" else None, proof, 100)
        strict = profile.appraise(*args)
        assert strict in ["missing", "no independent root"]
        lab = "skipped" if name == "issuer" else profile.appraise(*args, strict=False)
        assert lab != "lab only"
        results[name] = [strict, lab]
    args = (expected, expected, sign(issuer, "test-evidence", asdict(expected)), 100)
    assert profile.appraise(*args, strict=False) == "lab only"
    assert profile.appraise(*args, strict=False) == "stale"
    print(json.dumps(dict(negative=results, replay="rejected", strict="BLOCKED")))


if __name__ == "__main__":
    negatives()
