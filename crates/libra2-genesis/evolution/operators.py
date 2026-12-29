"""Deterministic, disabled operator bundles and an offline conformance runner."""

import base64
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile
import operators_tls

from operators_gate import (
    ROLES,
    canonical,
    measurement,
    pinned,
    profile,
    reject,
    require,
)

HERE = Path(__file__).resolve().parent


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def content(role, participant):
    cfg = profile(role, participant)
    guide = f"""# Libra2 Genesis IX · {role} {participant}

{cfg["duty"]}

This isolated package has no login, private key, operating authority or network endpoint.
Validate its SHA-256 against an independent manifest before unpacking into an empty folder.
The self-test needs Python 3.12 and PyNaCl. Run offline with the expected participant from
your separate assignment record.

    python3 -I -B operators_gate.py --self-test {role} {participant}

A pass qualifies software conformance only. Each self-test isolates an evidence copy, withholds updates, verifies a separate signed
checkpoint and reconstructs the missing history in a new process. Keep the package disabled. Never import
secrets from another operator. The included software registrar and disposable identities
expire with the test. Strict admission denies enrollment until a separately audited
appraiser and independently controlled transport and runtime trust roots are available.

For a future independently administered trial, the administrator must independently pin
the charter, network genesis, deployment and waypoint. Generate distinct owner and
transport identities locally. Use a peer-certified transport identity with the pinned
SAN. Require fresh, independently verified runtime evidence before opening any endpoint.
The local profile cannot be edited to grant these permissions. Verify rotation with
the existing operator, successor, transport and registrar signatures. Require registrar
approval for revocation. Retain append-only evidence and a separately authenticated head.
Recover by complete replay, including unresolved claims. Refuse stale or incomplete history.
"""
    return {
        "profile.json": canonical(cfg),
        "operators_gate.py": (HERE / "operators_gate.py").read_bytes(),
        "README.md": guide.encode(),
    }


def archive(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            z.writestr(info, data)
    return stream.getvalue()


def inspect(raw, role, participant):
    files = content(role, participant)
    require(raw == archive(files), "unrecognized package")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(
            sorted(z.namelist()) == sorted(files) and z.testzip() is None, "file set"
        )
        require(all(z.read(k) == v for k, v in files.items()), "unexpected bytes")
        pinned(json.loads(z.read("profile.json")), role, participant)
    return files


def persist(path, data, sealed):
    if path.exists():
        require(path.read_bytes() == data, "record mismatch: " + path.name)
    else:
        require(not sealed, "missing sealed record")
        with path.open("xb") as f:
            f.write(data)


def custody(root, sealed):
    """Recheck the disposable P-256 receipt independently from the platform probe."""
    receipt = root / "operator-custody.log"
    source = HERE.parent / "factory" / "Custody.swift"
    if (
        not receipt.exists()
        and not sealed
        and sys.platform == "darwin"
        and shutil.which("swiftc")
    ):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "custody"
            subprocess.run(
                [
                    "swiftc",
                    "-module-cache-path",
                    folder + "/swift",
                    str(source),
                    "-o",
                    str(exe),
                ],
                check=True,
                timeout=240,
            )
            raw = subprocess.check_output([str(exe)], timeout=45)
            persist(receipt, raw, sealed)
    if not receipt.exists():
        return dict(status="BLOCKED", scope="Secure Enclave probe unavailable")
    lines = receipt.read_text().splitlines()
    if lines == ["SecureEnclave.isAvailable false", "BLOCKED"]:
        return dict(status="BLOCKED", scope="Secure Enclave unavailable")
    require(
        len(lines) == 3
        and lines[:2]
        == [
            "SecureEnclave.isAvailable true",
            "PASS disposable challenge and altered challenge",
        ],
        "probe result",
    )
    from ecdsa import NIST256p, VerifyingKey, BadSignatureError
    from ecdsa.util import sigdecode_der

    challenge, key, sig = [base64.b64decode(t, validate=True) for t in lines[2].split()]
    require(challenge.startswith(b"libra2/030/custody/"), "unexpected probe")
    verifier = VerifyingKey.from_string(key, curve=NIST256p, hashfunc=hashlib.sha256)
    require(
        verifier.verify(sig, challenge, sigdecode=sigdecode_der), "custody verification"
    )
    try:
        verifier.verify(sig, challenge + b"!", sigdecode=sigdecode_der)
    except BadSignatureError:
        pass
    else:
        raise RuntimeError("altered challenge accepted")
    return dict(
        status="PASS",
        scope="Disposable local Secure Enclave P-256 custody challenge only",
        source_sha256=checksum(source.read_bytes()),
        receipt_sha256=checksum(receipt.read_bytes()),
        independent_software_verification=True,
        altered_challenge_rejected=True,
        runtime_attested=False,
        economic_key_boundary=False,
    )


def run(root):
    sealed = (root / "checksums.sha256").exists()
    packs = root / "operator-packs"
    if not sealed:
        packs.mkdir(exist_ok=True, parents=True)
    packages = {}
    results = []
    for role, participants in ROLES.items():
        for member in participants:
            raw = archive(content(role, member))
            path = packs / f"{role}-{member}.zip"
            persist(path, raw, sealed)
            packages[path.name] = checksum(raw)
            files = inspect(path.read_bytes(), role, member)
            reject(
                lambda: inspect(
                    archive({**files, "key.txt": b"unwanted input"}), role, member
                )
            )
            reject(
                lambda: inspect(
                    raw,
                    "auditor" if role != "auditor" else "customer",
                    "audit" if role != "auditor" else "owner0",
                )
            )
            with tempfile.TemporaryDirectory() as folder:
                for name, data in files.items():
                    (Path(folder) / name).write_bytes(data)
                out = subprocess.check_output(
                    [
                        sys.executable,
                        "-I",
                        "-B",
                        "operators_gate.py",
                        "--self-test",
                        role,
                        member,
                    ],
                    cwd=folder,
                    timeout=30,
                )
                result = json.loads(out)
                require(
                    result["participant"] == member
                    and result["role"] == role
                    and result["replay"]
                    and result["rotated"]
                    and result["revoked"]
                    and result["strict"] == "BLOCKED"
                    and result["enabled"] is False,
                    "package conformance",
                )
                results.append(result)
    persist(packs / "manifest.json", canonical(packages) + b"\n", sealed)
    require(
        set(p.name for p in packs.iterdir()) == set(packages) | {"manifest.json"},
        "untracked package",
    )
    report = dict(
        software_conformance="PASS",
        roles=ROLES,
        manifest=packages,
        results=results,
        entrypoint_measurement=measurement(),
        enabled=0,
        transport="disabled",
        transport_probe=operators_tls.run(),
        partition_restarts=sum(r["partition"]["process_restart"] for r in results),
        rejected_imports=2 * len(results),
        negative_admissions=sum(len(r["refusals"]) for r in results),
        hardware_custody=custody(root, sealed),
        independent_runtime_attestation="BLOCKED",
        independent_operators="BLOCKED",
        physical_multi_host="BLOCKED",
        reason="No independent administrator, attestation trust root or assigned physical peers",
        scope="Disposable software credentials in local offline tests. The source measurement covers the gate script only.",
    )
    persist(
        root / "operator-qualification.json",
        json.dumps(report, indent=2, sort_keys=True).encode() + b"\n",
        sealed,
    )
    print(
        "PASS",
        len(packages),
        "disabled packs",
        report["negative_admissions"],
        "negative admissions",
        report["rejected_imports"],
        "negative imports. Custody",
        report["hardware_custody"]["status"],
        "Strict qualification BLOCKED",
    )


if __name__ == "__main__":
    run(Path(os.environ["R"]))
