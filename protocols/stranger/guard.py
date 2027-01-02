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
inspect = cmd in {
    "v250-audit",
    "v250-checksums",
    "v250-doctor",
    "v250-report",
    "v240-audit",
    "v240-checksums",
    "v240-doctor",
    "v240-rebuild",
    "v240-report",
    "v230-audit",
    "v230-checksums",
    "v230-doctor",
    "v220-audit",
    "v220-transfer",
    "v220-checksums",
    "v220-help",
    "v220-doctor",
    "v220-model",
    "v220-rebuild",
    "v220-compare",
    "v220-economics",
    "v210-history",
    "v210-help",
    "v210-audit",
    "v210-checksums",
    "v210-doctor",
    "v210-model",
    "v210-compare",
    "v210-rebuild",
    "v210-economics",
    "v200-help",
    "v200-compare",
    "v200-rebuild",
    "v200-audit",
    "v200-test",
    "v200-economics",
} or (
    cmd.removeprefix("v190-")
    in "audit checksums receipt status admission recovery exit performance help".split()
)
for p in (
    root,
    dest,
    root / "private",
    root / "active",
    root / "fed",
    root / "sim19",
    root / "blst.dylib",
    root / "policies",
):
    clean(str(p))
    for a in (p, *p.parents):
        if (a / "checksums.sha256").exists() and not inspect:
            reject(str(a))
        if re.fullmatch(r"\.genesis-v0\.([0-9]+)\.0", a.name) and int(
            a.name.split(".")[2]
        ) < (
            23
            if cmd.startswith("v230-")
            else 22
            if cmd.startswith("v220-")
            else (
                21 if cmd.startswith("v210-") else 20 if cmd.startswith("v200-") else 19
            )
        ):
            reject(str(a))
if dest.exists():
    for item in dest.rglob("*"):
        if item.is_symlink() or (item.is_file() and item.stat().st_nlink > 1):
            reject(str(item))
if cmd == "v190-all" and dest.exists() and any(dest.iterdir()):
    reject("v190-all needs an empty run")

if root.exists() and (root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077):
    reject("use a root you own with mode 0700")
if not inspect:
    for p in (root / "policies" / "loopback.sb", root / "policies" / "offline.sb"):
        clean(str(p))
        if p.exists() and (not p.is_file() or p.stat().st_nlink != 1):
            reject(str(p))
    if dest.exists() and any(dest.rglob("checksums.sha256")):
        reject("sealed child")


if cmd.startswith(("v220-", "v230-")):
    if (
        not re.fullmatch(r"[a-zA-Z0-9._-]{1,80}", dest.name)
        or dest.parent != root / "runs"
    ):
        reject("one named run immediately below V/runs")
    if dest.exists() and (
        dest.stat().st_uid != os.getuid() or dest.stat().st_mode & 0o077
    ):
        reject("owner-only run directory required")
    if not inspect and (root / "checksums.sha256").exists():
        reject("sealed root")
