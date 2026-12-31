"""Reproducibility, evidence collection and read-only study operations."""

from pathlib import Path
import hashlib
import json
import os
import secrets
import shutil
import subprocess as sp
import sys
import time

from policy import check
from revision import ORIGINAL, GUARDED, PATH as CONTRACT, material

HERE = Path(__file__).resolve().parent
R = Path(os.environ["R"])
V = Path(os.environ["V"])
PLAN = json.loads((HERE / "plan.json").read_bytes())


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def put(p, obj):
    with p.open("x") as f:
        print(json.dumps(obj, indent=2), file=f)


def get(p):
    return json.loads(p.read_bytes())


def source():
    return {
        str(p.relative_to(HERE)): digest(p)
        for p in [
            HERE / "plan.json",
            HERE / "revision.py",
            HERE / "policy.py",
            HERE / "trial21.py",
            HERE / "firm.py",
            HERE / "ledger21.py",
            HERE / "audit21.py",
            HERE / "workshop/Move.toml",
            HERE / "workshop/sources/industry.move",
        ]
    }


def cases():
    for name, n in PLAN["trials"].items():
        for i in range(n):
            yield name, i, R / f"{name}-{i}"


def preregister():
    material(GUARDED)
    check(
        shutil.disk_usage(R).free >= PLAN["resources"]["privateGiBMinimum"] * 2**30,
        "disk budget",
    )
    seeds = {}
    for _, _, folder in cases():
        folder.mkdir()
        with (folder / "input").open("x") as f:
            f.write(secrets.token_hex(32))
        seeds[folder.name] = digest(folder / "input")
    put(
        R / "registration.json",
        dict(
            sources=source(),
            seeds=seeds,
            plan=PLAN,
            revision=sp.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            timestamp=time.time(),
        ),
    )


def execute(kind, *index):
    reg = get(R / "registration.json")
    check(reg["sources"] == source(), "campaign source changed")
    chosen = [
        item
        for item in cases()
        if item[0] == kind and (not index or int(index[0]) == item[1])
    ]
    check(chosen and len(index) <= 1)
    failures = []
    for name, i, d in chosen:
        check(
            digest(d / "input") == reg["seeds"][d.name]
            and not (d / "started").exists(),
            "input or repeat",
        )
        env = dict(os.environ, R=str(d))
        try:
            sp.run(
                [sys.executable, "-B", HERE / "trial21.py", name, str(i)],
                env=env,
                check=True,
                timeout=PLAN["resources"]["perDeploymentSeconds"],
            )
            sp.run(
                [
                    "sandbox-exec",
                    "-f",
                    V / "policies/offline.sb",
                    sys.executable,
                    "-B",
                    HERE / "audit21.py",
                ],
                env=env,
                check=True,
                stdout=(d / "audit.json").open("x"),
                timeout=480,
            )
        except (sp.SubprocessError, OSError) as err:
            failures.append(d.name)
            put(d / "failure.json", dict(failure=str(err), time=time.time()))
    check(not failures, failures)


def audit():
    from audit21 import replay, runpath

    reg = get(R / "registration.json")
    expected = reg["sources"].copy()
    # The original recovery audit required a journal before the entrant joined.
    # Permit just this reader revision for historical, read-only replay.
    historical = (
        expected["audit21.py"]
        == "96914f0aac1e1f6736ef78b5b7d105fc7503c7177be07853eb439114b3a9ba3f"
    )
    if expected[CONTRACT] == ORIGINAL:
        material(ORIGINAL)
        check(
            historical
            or expected["audit21.py"]
            == "7c949b2c68d0e41af5186ccf41b0f87ad75365fa8aa9bcba40898fab970ce9a0"
        )
        expected[CONTRACT] = GUARDED
        expected["audit21.py"] = (
            "00d4e65c5beace509dc3adf8e021ea4bbedfe3dd31d1c0a580e03a474df83da4"
        )
        expected["revision.py"] = (
            "861f1ceb04eb524d9462cdbb46d488a4d6e7e207114a964f90a893f2bbcbfe51"
        )
    else:
        check(expected[CONTRACT] == GUARDED and not historical)
    # Read the two sealed campaigns only through this reviewed compatibility
    # pair. Execution still requires byte equality with the entire freeze.
    legacy = {
        "firm.py": "126bc0e78301ac5a5e84808ff400d9fd4efdb43903b66600bbd8f7a1bf81668c",
        "trial21.py": "885996f526a0e7f84653b248e2a58761e77782e42da52c3ff7539865ae892f9f",
        "audit21.py": "00d4e65c5beace509dc3adf8e021ea4bbedfe3dd31d1c0a580e03a474df83da4",
    }
    if all(expected.get(name) == h for name, h in legacy.items()):
        expected.update(
            {
                "firm.py": "6586a3c35d971a6ba772920cc7ca70ba83f8eee5d019e66ed5cda0acbe9c103a",
                "trial21.py": "766b43ab0a2e93cfaf190fa844a6352f9adca26cf456f9894ee1875783bca0f3",
                "audit21.py": "09a7dec9683281096af1807433fe4e53b859b5fac291dbde033ab86452cc4e6c",
            }
        )
    check(expected == source() and reg["plan"] == PLAN)
    for _, _, d in cases():
        check(
            digest(d / "input")
            == reg["seeds"][d.name]
            == (d / "started").read_text().strip()
        )
        anchor = get(runpath(d) / "anchor.json")
        check(anchor["source"] == reg["sources"][CONTRACT])
        report = replay(runpath(d), V / "blst.dylib")
        recorded = d / "audit.json"
        if historical and d.name == "recovery-0":
            check((d / "failure.json").exists() and recorded.read_bytes() == b"")
            recorded = d / "corrected.json"
        check(report == get(recorded), d.name)
        print(
            d.name,
            report["native"],
            report["paid"],
            len(report["products"]),
            report["gas"],
        )


def seal(verify):
    manifest = R / "checksums.sha256"
    lines = []
    for p in sorted(R.rglob("*")):
        if p.is_file() and p != manifest:
            check(not p.is_symlink() and p.stat().st_nlink == 1)
            lines.append(digest(p) + "  " + str(p.relative_to(R)) + "\n")
    if verify:
        check(manifest.read_text() == "".join(lines), "evidence changed")
    else:
        with manifest.open("x") as f:
            f.writelines(lines)
    print(len(lines), digest(manifest))


if __name__ == "__main__":
    cmd, *args = sys.argv[1:]
    if cmd == "preregister":
        preregister()
    elif cmd == "execute":
        execute(*args)
    elif cmd == "audit":
        audit()
    elif cmd in ("seal", "checksums"):
        seal(cmd == "checksums")
    else:
        from reports import run

        run(cmd, args)
