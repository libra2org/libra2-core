"""Produce reproducible, offline conformance packs. No secret or network input."""

import hashlib, json, os
from pathlib import Path
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROLES = [
    ["owner0", "consumer"],
    ["owner1", "plant"],
    ["owner2", "clock"],
    ["owner3", "owner4", "custody", "issuer"],
]
GROUPS = [[0, 1], [2, 3], [4, 5], [6]]


def bundles(directory):
    directory.mkdir(exist_ok=True)
    hashes = {}
    files = {
        f: (HERE / f).read_bytes()
        for f in [
            "EXECUTION.md",
            "plant.py",
            "plant_test.py",
            "policies.py",
            "check.py",
            "conformance.py",
        ]
    }
    policy = (HERE.parents[1] / "genesis-v2/src/lab/exchange.rs").read_bytes()
    for i, validators in enumerate(GROUPS):
        profile = dict(
            group=i,
            validators=validators,
            operators=ROLES[i],
            threshold=5,
            seats=7,
            enabled=False,
            policy_source_sha256=hashlib.sha256(policy).hexdigest(),
            trust="UNQUALIFIED",
            transport="none",
        )
        path = directory / f"group-{i}.zip"
        with ZipFile(path, "w") as z:
            for name, data in sorted(
                {
                    **files,
                    "profile.json": json.dumps(profile, sort_keys=True).encode(),
                }.items()
            ):
                z.writestr(ZipInfo(name), data)
        with ZipFile(path) as z:
            assert set(z.namelist()) == set(files) | {"profile.json"}
            assert z.testzip() is None and json.loads(z.read("profile.json")) == profile
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (directory / "manifest.json").write_text(json.dumps(hashes, indent=2))
    assert sorted(sum(GROUPS, [])) == list(range(7))
    from subprocess import check_output
    from tempfile import TemporaryDirectory
    import sys

    for f in hashes:
        with TemporaryDirectory() as tmp:
            with ZipFile(directory / f) as z:
                z.extractall(tmp)
            print(
                check_output(
                    [sys.executable, "-B", "conformance.py"], cwd=tmp, text=True
                ).strip()
            )
    print(hashes)


if __name__ == "__main__":
    bundles(Path(os.environ["R"]) / "hosts")
