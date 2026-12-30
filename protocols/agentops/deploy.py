"""Local service packaging. Never exports a private key or authorizes a new host."""

from common import *
import signal, shutil


def qualify(t):
    require(t["seats"] == [[5, 6], [0, 1], [2, 3], [4]])
    # A declaration cannot establish independent administration.
    dims = "host admin custody power network recovery storage".split()
    shared = {k: len(set(a[k] for a in t["domains"])) < 4 for k in dims}
    return dict(shared=shared, physical="BLOCKED", attestation="BLOCKED")


def main(cmd):
    home = Path.cwd()
    if cmd == "package":
        p = Path(os.environ["V"]) / "operator-package"
        p.mkdir(exist_ok=True)
        for f in [
            "deploy.py",
            "common.py",
            "link.mjs",
            "wallet.mjs",
            "operator.mjs",
            "reference.mjs",
            "spec.json",
            "README.md",
        ]:
            shutil.copyfile(HERE / f, p / f)
        t = dict(
            seats=[[5, 6], [0, 1], [2, 3], [4]],
            domains=[
                dict.fromkeys(
                    "host admin custody power network recovery storage".split(), "lab"
                )
                for _ in range(4)
            ],
        )
        save(p / "topology.json", t)
        print(qualify(load(p / "topology.json")))
        return
    if cmd == "qualify":
        print(qualify(load(home / "topology.json")))
        return
    require((home / "operator.json").is_file())
    if cmd == "export":
        path = Path(sys.argv[2])
        require(path.is_absolute() and not path.exists())
        path.mkdir(mode=0o700)
        for f in [
            *home.glob("*.bcs"),
            home / "pin.json",
            home / "deployment.json",
            *home.glob("export/*.json"),
            home / "export/trace.ndjson",
        ]:
            require(not f.is_symlink())
            shutil.copyfile(f, path / f.name)
        return
    if cmd in ("status", "health"):
        print(
            load(home / "export/resources.json"),
            "pending",
            (home / "pending.json").exists(),
        )
        if cmd == "health":
            require(
                time.time() - (home / "export/resources.json").stat().st_mtime < 10,
                "stale",
            )
        return
    require(cmd in ("start", "recover"))
    # Foreground service. Use the owning service manager's stop on this process.
    os.execv(os.environ["NODE"], [os.environ["NODE"], str(HERE / "operator.mjs")])


if __name__ == "__main__":
    main(sys.argv[1])
