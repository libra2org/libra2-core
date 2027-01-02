"""Reproducible local artifacts for Genesis XXIV. Excludes signing homes and private truth."""

import hashlib, json, os, shutil, subprocess, sys, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
V = Path(os.environ["V"])
R = Path(os.environ["R"])
W = Path(os.environ["ROOT"])
STD = HERE.parent / "standard"
CONT = HERE.parent / "continuity"
PY = os.environ.get("ALINK_PY", sys.executable)
NODE = os.environ["NODE"]


def check(ok, why="refused"):
    if not ok:
        raise ValueError(why)


def sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def put(p, value):
    with Path(p).open("x") as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write("\n")


def source():
    return {
        p.relative_to(HERE.parent).as_posix(): sha(p)
        for base in (HERE, STD, CONT)
        for p in sorted(base.rglob("*"))
        if p.is_file() and p.suffix in [".py", ".mjs", ".move", ".toml", ".md", ".sh", ".json", ".html"] and "build" not in p.parts
    }


def archive(name, data):
    data = dict(data)
    data["MANIFEST.sha256"] = "".join(hashlib.sha256(data[k]).hexdigest() + "  " + k + "\n" for k in sorted(data)).encode()
    with zipfile.ZipFile(name, "x") as f:
        for k, b in sorted(data.items()):
            f.writestr(zipfile.ZipInfo(k), b, zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(name) as f:
        check(not f.testzip() and sorted(f.namelist()) == sorted(data))
        check(all(f.read(k) == v for k, v in data.items()))
    return sha(name)


def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=kw.pop("timeout", 600), **kw)
    check(p.returncode == 0, p.stderr[-800:])
    return p.stdout


def packet():
    """Source-free implementer packet: normative text, canonical bytes, vectors, negative cases, brief."""
    vectors = json.loads((V / "release" / "conformance-public.json").read_text())
    files = {n: (HERE / n).read_bytes() for n in ("SPEC.md", "NATIVE.md", "FIRST-CONTACT.md")}
    files["registry.json"] = json.dumps(dict(
        tag="ALink/24", profiles=["core/1", "bilateral/1", "native-evidence/24", "alternative-settlement/1"],
        charter=dict(module="institution::lot", version="exit-0.24.0", source=sha(HERE / "workshop/sources/exit.move"), chain=4),
        limits=dict(lifetimeGross=1_000_000, commonMandate=3_000_000, openPerRoot=2, busyPerSupplier=3, jobs=96, grantSlots=6, price=[120_000, 450_000], ceiling=200_000, lots=6, reserveFloor=3_200_000, protected=240_000, fee=40_000),
        refusalCodes=dict(AUTH=1, DATA=2, CAP=3, STATE=4, TIME=5, MONEY=6, GROUP_CAP=7),
        clock="authenticated ledger time of the proof's ledger info (seconds)",
        proofAccess="AgentWallet stranger-proof over loopback REST, or any reader of TransactionWithProof + LedgerInfo",
        exit=["leave(root) by the controller", "withdraw(root, amount) of liquid credit", "an outside settlement service needs no permission"],
        unsupported=["public network", "real assets", "cross-deployment recovery"],
    ), indent=1, sort_keys=True).encode()
    files["vectors.json"] = json.dumps(dict(summary={k: v for k, v in vectors["summary"].items() if k != "results"}, cases=vectors["cases"],
                                            results=vectors["summary"]["results"][:20]), indent=1, sort_keys=True).encode()
    files["histories.json"] = (V / "release" / "histories.json").read_bytes()
    files["reserve.json"] = (V / "release" / "reserve.json").read_bytes()
    files["report-form.md"] = b"# First-attempt report form\n\n- Language and standard libraries used\n- First ambiguity met in the packet\n- Failed builds (count, cause)\n- Refusals issued (proposal, reason code)\n- Verified purchases (boundary version, proof digest)\n- Replacement direction exercised\n- Elapsed effort (hours)\n- Assistance received (none = unaided)\n"
    name = R / "Libra2-Genesis-v0.24.0-Implementer-Kit.zip"
    return dict(sha256=archive(name, files), path=name.name, files=sorted(files))


def references():
    files = {}
    for base, prefix in ((HERE, "exit/"), (STD, "standard/"), (CONT, "continuity/")):
        for p in sorted(base.rglob("*")):
            if p.is_file() and p.suffix in (".py", ".md", ".sh", ".mjs", ".move", ".toml") and "build" not in p.parts:
                files[prefix + p.relative_to(base).as_posix()] = p.read_bytes()
    for n in ("agent_ops.py",):
        files["sdk/python/" + n] = (W / "libra2-python-sdk/examples" / n).read_bytes()
    files["sdk/typescript/agent-ops.mts"] = (W / "libra2-ts-sdk/examples/agent-ops.mts").read_bytes()
    name = R / "Libra2-Genesis-v0.24.0-Reference-Kit.zip"
    return dict(sha256=archive(name, files), path=name.name, files=len(files))


def inventory():
    result = {}
    for p in sorted(R.rglob("*")):
        if not p.is_file() or p == R / "checksums.sha256":
            continue
        check(not p.is_symlink() and p.name not in ["secret", "keys", "pending.json", "submit"], "refused: private material in R")
        result[p.relative_to(R).as_posix()] = sha(p)
    return "".join(v + "  " + k + "\n" for k, v in result.items())


def execute(op, args):
    if op == "doctor":
        return dict(freeBytes=shutil.disk_usage(V).free,
                    versions={n: sha(Path(os.environ["BIN"]) / n) for n in ("agent-wallet", "libra2-node", "libra2", "evolution")},
                    node=run([NODE, "-v"]).strip(), python=sys.version.split()[0], sandbox=os.path.exists("/usr/bin/sandbox-exec"),
                    charter=sha(HERE / "workshop/sources/exit.move"), reference=sha(CONT / "workshop/sources/industry.move"))
    if op == "baseline":
        # Every XXIII digest must still verify: against the live workspace, or, for the few repository
        # files XXIV legitimately edits (router, docs scripts), against the read-only snapshot in V/old.
        manifest = W / "GENESIS-v0.23.0-SHA256SUMS"
        check(sha(manifest) == "118d689229f0de769aa40b7b7c64b8d272ca56896122f8cd176b0f07ebf205bb", "XXIII manifest identity")
        lines = manifest.read_text().splitlines()
        live, snap, bad = 0, [], []
        for line in lines:
            h, rel = line.split("  ", 1)
            if (W / rel).is_file() and sha(W / rel) == h:
                live += 1
            elif (V / "old" / rel).is_file() and sha(V / "old" / rel) == h:
                snap.append(rel)
            else:
                bad.append(rel)
        check(len(lines) == 2129 and not bad, "baseline changed: " + ", ".join(bad[:5]))
        return dict(verified=len(lines), live=live, snapshot=snap, sha256=sha(manifest))
    if op == "build":
        for p in HERE.glob("*.py"):
            compile(p.read_bytes(), p.name, "exec")
        for p in HERE.glob("*.mjs"):
            run([NODE, "--check", str(p)], timeout=60)
        pkg = V / "tmp" / "build-exit"
        if pkg.exists():
            shutil.rmtree(pkg)
        shutil.copytree(HERE / "workshop", pkg)
        (pkg / "Move.toml").write_text((HERE / "workshop/Move.toml").read_text().replace("../../../libra2-move", str(HERE.parents[1] / "libra2-move")))
        run(["sandbox-exec", "-f", str(V / "policies/offline.sb"), str(Path(os.environ["BIN"]) / "libra2"), "move", "compile", "--package-dir", str(pkg),
             "--named-addresses", "institution=0x1234", "--skip-fetch-latest-git-deps"], timeout=900)
        return dict(compiled=True, files=source())
    if op == "model":
        run([PY, "-I", str(HERE / "histories.py"), str(V / "release/histories.json"), "--random", args[0] if args else "2000"], timeout=1800)
        d = json.loads((V / "release/histories.json").read_text())
        return dict(status=d["status"], exhaustive={k: v for k, v in d["exhaustive"].items() if not k.startswith("minimal")}, random={k: v for k, v in d["random"].items() if not k.startswith("minimal")})
    if op in ("vectors", "conformance"):
        return json.loads(run([PY, "-I", str(HERE / "conformance24.py"), str(V / "release/conformance-public.json")], timeout=600).strip().splitlines()[-1])
    if op == "reserve":
        return json.loads(run([PY, "-I", str(HERE / "reserve.py"), str(W / ".genesis-v0.22.0/runs"), str(W / ".genesis-v0.23.0/runs"), str(V / "runs"), str(V / "release/reserve.json")], timeout=600).strip().splitlines()[-1])
    if op == "packet":
        return packet()
    if op == "export":
        return references()
    if op == "crosswalk":
        return run([PY, "-I", str(HERE / "crosswalk.py"), str(W / ".genesis-v0.23.0/release/acceptance.json"), str(V / "release/crosswalk.json")]).strip()
    if op == "faults":
        return run([PY, "-I", str(HERE / "faults.py"), "score", str(V / "release/faults-frozen.json"), str(V / "runs"), str(V / "release/faults.json")]).strip()
    if op == "independent":
        print(json.dumps(dict(status="BLOCKED", requires=["unfamiliar consenting author", "separate custody", "separate physical site"],
                              deliverable="FIRST-CONTACT.md in the implementer kit is the ready-to-run invitation brief; nothing is sent")))
        sys.exit(3)
    if op == "audit":
        # The XXIV reconciliation of one completed run: every receipt through two readers, aborted
        # receipts with gas, supply against balances, vault, bonds, reserve and protected amount.
        # Refuses to overwrite an earlier audit of the same run.
        check((R / "trial").exists(), "missing completed native trial in R")
        out = R / "books.json"
        run([PY, "-I", str(HERE / "books24.py"), str(out), R.name])
        return json.loads(out.read_text())[0]
    if op == "seal":
        data = inventory()
        check(data)
        with (R / "checksums.sha256").open("x") as f:
            f.write(data)
        return sha(R / "checksums.sha256")
    if op == "checksums":
        check(inventory() == (R / "checksums.sha256").read_text(), "directory changed since seal")
        return dict(verified=sha(R / "checksums.sha256"))
    raise ValueError(op)


if __name__ == "__main__":
    print(json.dumps(execute(sys.argv[1], sys.argv[2:])))
