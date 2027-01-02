"""Offline commands of Genesis XXV. Nothing here reads a signing home or starts a validator."""
import hashlib, json, os, shutil, subprocess, sys, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent; V, R, W = (Path(os.environ[k]) for k in ("V", "R", "ROOT")); O = V / "release"; PROTO = HERE.parent
PY, NODE = os.environ.get("ALINK_PY", sys.executable), os.environ["NODE"]
TEXT = (".py", ".mjs", ".move", ".toml", ".md", ".sh")
MANIFEST, COUNT = "6fae163b", 3044


def check(ok, why="refused"):
    if not ok: raise SystemExit("REFUSED: " + str(why))


def sha(p):
    with Path(p).open("rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()


def run(*cmd, timeout=900):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout); check(p.returncode == 0, (p.stdout + p.stderr)[-700:]); return p.stdout


last = lambda s: json.loads(s.strip().splitlines()[-1])


def archive(name, data):
    data = dict(data); data["MANIFEST.sha256"] = "".join(hashlib.sha256(data[k]).hexdigest() + "  " + k + "\n" for k in sorted(data)).encode()
    with zipfile.ZipFile(R / name, "x") as f:
        for k, b in sorted(data.items()): f.writestr(zipfile.ZipInfo(k), b, zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(R / name) as f: check(not f.testzip() and all(f.read(k) == v for k, v in data.items()), "archive")
    return dict(file=name, sha256=sha(R / name), files=len(data))


def doctor():
    return dict(freeBytes=shutil.disk_usage(V).free, python=sys.version.split()[0], node=run(NODE, "-v").strip(), binaries={n: sha(Path(os.environ["BIN"]) / n) for n in ("agent-wallet", "libra2-node", "libra2")}, charter=sha(HERE / "workshop/sources/return.move"))


def baseline():
    m = W / "GENESIS-v0.24.0-SHA256SUMS"; check(sha(m).startswith(MANIFEST), "v0.24.0 manifest identity"); live, snap, bad = 0, [], []; lines = m.read_text().splitlines()
    for line in lines:
        h, rel = line.split("  ", 1)
        if (W / rel).is_file() and sha(W / rel) == h: live += 1
        elif (V / "old" / rel).is_file() and sha(V / "old" / rel) == h: snap.append(rel)
        else: bad.append(rel)
    check(len(lines) == COUNT and not bad, bad[:5]); r = dict(status="PASS", verified=len(lines), live=live, snapshot=snap, manifest=sha(m)); (O / "baseline.json").write_text(json.dumps(r, indent=1)); return dict(r, snapshot=len(snap))


def build():
    sys.path.insert(0, str(HERE)); from lab25 import naive
    for p in HERE.glob("*.py"): compile(p.read_bytes(), p.name, "exec")
    for p in HERE.glob("*.mjs"): run(NODE, "--check", p)
    src = (HERE / "workshop/sources/return.move").read_text(); out = {}
    for name, text in (("return", src), ("naive", naive(src))):
        d = V / "tmp" / ("build-" + name)
        if d.exists(): shutil.rmtree(d)
        (d / "sources").mkdir(parents=True); (d / "sources/return.move").write_text(text); (d / "Move.toml").write_text((HERE / "workshop/Move.toml").read_text().replace("../../../libra2-move", str(PROTO.parent / "libra2-move")))
        run("sandbox-exec", "-f", V / "policies/offline.sb", Path(os.environ["BIN"]) / "libra2", "move", "compile", "--package-dir", d, "--named-addresses", "institution=0x1234", "--skip-fetch-latest-git-deps"); out[name] = hashlib.sha256(text.encode()).hexdigest()
    return dict(compiled=out)


def vectors():
    sys.path.insert(0, str(HERE)); import agree25, calc
    qs = list(agree25.vectors()); pick = qs[:: max(1, len(qs) // 120)]; model = json.loads((O / "model.json").read_text()); small = model["calculators"]["v0.24.0"]["smallest"]
    import model25; m = model25.market(small["case"]); pol = dict(principal=model25.ID["P"], pin=m["pin"], workers={model25.ID["W1"]: dict(maxExposure=1_000_000, lots=list(small["case"]["lots"]))})
    q = dict(op="decide", market=m, root=model25.ID["P"], time=model25.NOW, policy=pol, proposal=small["proposal"]); check(json.loads(calc.answer(q))["allow"] is False, "regression")
    return [dict(question=x, answer=json.loads(calc.answer(x))) for x in pick] + [dict(question=q, answer=json.loads(calc.answer(q)), note="smallest case that v0.24.0 answers unsafely", witness=small["witness"])]


def packet():
    v = vectors(); reg = dict(tag="ALink/25", profiles=["core/1", "bilateral/1", "native-evidence/25", "return/1", "alternative-settlement/1"], charter=dict(module="institution::lot", version="return-0.25.0", source=sha(HERE / "workshop/sources/return.move"), chain=4),
                              limits=dict(lifetimeGross=1_000_000, commonMandate=3_000_000, openPerRoot=2, busyPerSupplier=3, jobs=96, people=12, workerSlots=6, price=[120_000, 450_000], ceiling=200_000, lots=6, fee=40_000, offerSeconds=3600, intervalVersions=4096),
                              codes=dict(AUTH=1, DATA=2, CAP=3, STATE=4, TIME=5, MONEY=6, GROUP_CAP=7), decision="HOLD")
    form = "# First attempt\n\n- Language and libraries\n- First sentence of the packet that was unclear\n- First vector that disagreed\n- Failed attempts and their cause\n- Refusals and their reasons\n- Return completed: boundary version, job, remaining authority\n- Hours\n- Who helped (nobody = unaided)\n"
    data = {n: (HERE / n).read_bytes() for n in ("SPEC.md", "NATIVE.md", "FIRST-CONTACT.md", "ERRATUM-v0.24.0.md")}; data["ALINK-24-SPEC.md"] = (PROTO / "exit/SPEC.md").read_bytes()
    data.update({"registry.json": json.dumps(reg, indent=1, sort_keys=True).encode(), "vectors.json": json.dumps(v, indent=1, sort_keys=True).encode(), "model.json": (O / "model.json").read_bytes(), "report-form.md": form.encode()})
    return archive("Libra2-Genesis-v0.25.0-Implementer-Kit.zip", data)


def export():
    data = {}
    for base in ("return", "exit", "standard", "continuity", "stranger", "industry"):
        for p in sorted((PROTO / base).rglob("*")):
            if p.is_file() and p.suffix in TEXT and "build" not in p.parts: data[p.relative_to(PROTO).as_posix()] = p.read_bytes()
    data["agent-wallet/wallet_proof.rs"] = (PROTO.parent / "crates/libra2-genesis/src/bin/support/wallet_proof.rs").read_bytes(); data["economy/plan.json"] = (O / "plan.json").read_bytes(); data["economy/seeds.json"] = (O / "seeds.json").read_bytes(); data["economy/economy.json"] = (O / "economy.json").read_bytes()
    return archive("Libra2-Genesis-v0.25.0-Reference-Kit.zip", data)


def economy():
    out = run(PY, "-I", HERE / "economy.py", "replay", O / "plan.json", O / "seeds.json"); f = O / "economy.json"
    if f.exists(): check(f.read_text() == out, "economy replay differs from the recorded result")
    else: f.write_text(out)
    return json.loads(out)["verdicts"]


def audit():
    check((R / "trial").exists(), "no completed trial in R"); run(PY, "-B", HERE / "books25.py", R / "books.json", R.name); return {k: v for k, v in json.loads((R / "books.json").read_text())[0].items() if k not in ("spans", "aborts")}


def inventory():
    rows = {}
    for p in sorted(R.rglob("*")):
        if p.is_file() and p != R / "checksums.sha256": check(not p.is_symlink() and p.name not in ("secret", "keys", "pending.json"), "private material in R"); rows[p.relative_to(R).as_posix()] = sha(p)
    check(rows, "R is empty"); return "".join(v + "  " + k + "\n" for k, v in rows.items())


def seal(): (R / "checksums.sha256").open("x").write(inventory()); return dict(seal=sha(R / "checksums.sha256"))
def checksums(): check(inventory() == (R / "checksums.sha256").read_text(), "R changed since it was sealed"); return dict(verified=sha(R / "checksums.sha256"))
def model(): return last(run(PY, "-I", HERE / "model25.py", O / "model.json"))
def conformance(): return last(run(PY, "-B", HERE / "agree25.py", O / "agreement.json"))
def crosswalk(): p = W / ".genesis-v0.24.0/release"; return last(run(PY, "-I", HERE / "crosswalk25.py", p / "acceptance.json", p / "crosswalk.json", O / "crosswalk.json"))


OPS = dict(doctor=doctor, baseline=baseline, build=build, model=model, conformance=conformance, economy=economy, packet=packet, export=export, crosswalk=crosswalk, audit=audit, seal=seal, checksums=checksums)
if __name__ == "__main__": print(json.dumps(OPS[sys.argv[1]]()))
