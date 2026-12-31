"""Rebuild the signed package for a particular publication, with no network access."""

from pathlib import Path
import os
import json
import re
import subprocess
import tempfile
import shutil

from audit20 import HERE, load, ok, publication


def rebuild(base):
    name = (base / "trial").read_text().strip()
    ok(re.fullmatch("z-x-e2p1c1-[0-9]+", name))
    run = base / name
    anchor = load(run / "anchor.json")
    publisher = anchor["addresses"]["publisher"]
    ok(re.fullmatch("[a-f0-9]{64}", publisher))
    with tempfile.TemporaryDirectory() as d:
        package = Path(d) / "package"
        dest = Path(d) / "package.json"
        shutil.copytree(HERE / "workshop" / "sources", package / "sources")
        manifest = (HERE / "workshop/Move.toml").read_text()
        # The CLI embeds the literal manifest in the package. Historical
        # deployments used an absolute dependency with case-sensitive spelling.
        if anchor.get("manifest") == "relative":
            (package.parent / "libra2-move").symlink_to(
                HERE.parents[1] / "libra2-move", target_is_directory=True
            )
            dependency = "../libra2-move"
        else:
            core = Path(os.environ.get("LIBRA2_CORE", HERE.parents[1]))
            ok(core.is_absolute() and core.samefile(HERE.parents[1]))
            dependency = str(core / "libra2-move")
        (package / "Move.toml").write_text(
            manifest.replace("../../../libra2-move", dependency)
        )
        subprocess.run(
            [
                Path(os.environ["BIN"]) / "libra2",
                "move",
                "build-publish-payload",
                "--package-dir",
                package,
                "--named-addresses",
                "institution=0x" + publisher,
                "--included-artifacts",
                "none",
                "--json-output-file",
                dest,
                "--skip-fetch-latest-git-deps",
                "--assume-yes",
            ],
            check=True,
            timeout=900,
            stdout=subprocess.DEVNULL,
        )
        args = publication(dest, anchor["payload"])
    (publish,) = [
        x
        for x in load(run / "verified-users.json")
        if x["function"] == "publish_package_txn"
    ]
    ok(
        publish["sender"] == publisher
        and publish["success"]
        and args == publish["args"]
    )
    receipt = load(run / "package.json")
    ok(receipt["function_id"] == "0x1::code::publish_package_txn")
    return dict(
        payload=anchor["payload"], publisher=publisher, transaction=publish["hash"]
    )


if __name__ == "__main__":
    print(json.dumps(rebuild(Path(os.environ["R"])), indent=2))
