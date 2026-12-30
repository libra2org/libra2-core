"""Only operate from a separately admitted service home. No provisioning secrets."""

from common import *
import ipaddress, shutil


def qualify(profile):
    require(profile["seats"] == [[5, 6], [0, 1], [2, 3], [4]])
    require(len(profile["domains"]) == 4)
    dims = "host administrator custody evidence network recovery attestation".split()
    return dict(
        shared={k: len(set(q[k] for q in profile["domains"])) < 4 for k in dims},
        hardware="BLOCKED",
        physical="BLOCKED",
        externalAudit="required",
    )


def validate(c):
    allowed = c["authorizedHosts"] if c["profile"] == "private" else ["127.0.0.1"]
    require(c["profile"] in ("private", "local") and c["name"] in c["peers"])
    for v in c["peers"].values():
        a = ipaddress.IPv4Address(v["host"])
        require(
            str(a) in allowed
            and (
                str(a) == "127.0.0.1"
                or any(
                    a in ipaddress.IPv4Network(s)
                    for s in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
                )
            )
        )
        require(
            1 <= v["port"] <= 65535
            and len(bytes.fromhex(v["cert"])) == 32
            and len(bytes.fromhex(v["key"])) == 32
        )
    require(c["api"].startswith("127.0.0.1:"))


def run(mode):
    home = Path.cwd()
    if mode == "package":
        dest = Path(os.environ["V"]) / "market-package"
        dest.mkdir(mode=0o700)
        shutil.copyfile(HERE.parent / "mesh/production.mjs", dest / "production.mjs")
        for (
            name
        ) in "README.md participant.rs wallet.mjs link.mjs operator.mjs reference.mjs spec.json common.py deploy.py vectors.json".split():
            shutil.copyfile(HERE / name, dest / name)
        op = dest / "operator.mjs"
        op.write_text(
            op.read_text().replace("../mesh/production.mjs", "./production.mjs")
        )
        dims = (
            "host administrator custody evidence network recovery attestation".split()
        )
        save(
            dest / "topology.json",
            dict(
                seats=[[5, 6], [0, 1], [2, 3], [4]],
                domains=[dict.fromkeys(dims, "lab") for i in range(4)],
            ),
        )
        print(qualify(load(dest / "topology.json")))
        return
    if mode == "qualify":
        print(qualify(load(home / "topology.json")))
        return
    validate(load(home / "operator.json"))
    if mode in ("start", "recover"):
        os.execv(os.environ["NODE"], [os.environ["NODE"], str(HERE / "operator.mjs")])
    if mode in ("health", "status"):
        file = home / "export/trace.ndjson"
        require(mode == "status" or time.time() - file.stat().st_mtime < 10)
        print("bytes", file.stat().st_size, "pending", (home / "pending.json").exists())
        return
    require(mode == "export")
    path = Path(sys.argv[2])
    require(path.is_absolute() and not path.exists())
    path.mkdir(mode=0o700)
    for f in [
        *home.glob("*.bcs"),
        home / "pin.json",
        home / "deployment.json",
        *home.glob("export/consumed-*.json"),
        home / "export/trace.ndjson",
    ]:
        require(
            f.resolve().is_relative_to(home)
            and not f.is_symlink()
            and f.is_file()
            and f.stat().st_nlink == 1
        )
        shutil.copyfile(f, path / f.name)


if __name__ == "__main__":
    run(sys.argv[1])
