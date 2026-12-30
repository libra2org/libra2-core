"""Check before mkdir, redirects or nested historical commands."""

from pathlib import Path
import sys, re, os

v, r, cmd = sys.argv[1:]


def reject(reason):
    raise SystemExit("Refusing unsafe study path: " + reason)


def clean(name):
    p = Path(name)
    if (
        not p.is_absolute()
        or p == Path("/")
        or ".." in p.parts
        or any(x.is_symlink() for x in (p, *p.parents))
    ):
        reject(name)
    return p.resolve()


root, dest = map(clean, (v, r))
if (
    not dest.is_relative_to(root / "runs")
    or dest == root / "runs"
    or root.is_relative_to(Path.cwd())
    or Path.cwd().is_relative_to(dest)
):
    reject(r)
inspect = (
    cmd.removeprefix("v180-")
    in "audit checksums market demand pricing reservations treasury concurrency admission renewal forecast interoperability consensus performance break-even help".split()
)
for p in (
    root,
    dest,
    root / "private",
    root / "active",
    root / "fed",
    root / "sim18",
    root / "policies",
):
    clean(str(p))
    for a in (p, *p.parents):
        if (a / "checksums.sha256").exists() and not inspect:
            reject(str(a))
        if (
            re.fullmatch(r"\.genesis-v0\.([0-9]+)\.0", a.name)
            and int(a.name.split(".")[2]) < 18
        ):
            reject(str(a))
if dest.exists():
    for item in dest.rglob("*"):
        if item.is_symlink() or (item.is_file() and item.stat().st_nlink > 1):
            reject(str(item))
if cmd == "v180-all" and dest.exists() and any(dest.iterdir()):
    reject("v180-all needs an empty run")
