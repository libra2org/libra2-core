"""Reproducible, local artifacts. Deliberately exclude signing homes and arbitrary input."""

import base64, hashlib, json, os, secrets, shutil, subprocess, sys, zipfile
from pathlib import Path
from effects import raw, agree, commit, strict, wire, HERE, check, proof
from conformance import vectors, audit_switch
from profile import TAG, OPS, ROLES, pack, digest, journal
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

V = Path(os.environ["V"])
R = Path(os.environ["R"])
C = HERE.parent / "continuity"
W = Path(os.environ["ROOT"])


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def put(p, value):
    with p.open("x") as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write("\n")


def source():
    return {
        p.relative_to(HERE.parent).as_posix(): sha(p)
        for base in (HERE, C)
        for p in sorted(base.rglob("*"))
        if p.is_file()
        and p.suffix in [".py", ".mjs", ".go", ".sh", ".move", ".toml", ".md", ".json"]
        and "build" not in p.parts
    }


def freeze():
    plan = dict(
        seed=secrets.token_hex(32),
        arrivals=[0, 180, 420, 780, 1100, 1400],
        duration=3600,
        files=source(),
        scope="hour, private market, same books, bounded operations",
    )
    put(R / "window.json", plan)
    (R / "freeze.sha256").open("x").write(sha(R / "window.json") + "  window.json\n")


def archive(name, data):
    data = dict(data)
    data["MANIFEST.sha256"] = "".join(
        hashlib.sha256(data[k]).hexdigest() + "  " + k + "\n" for k in sorted(data)
    ).encode()
    with zipfile.ZipFile(name, "x") as f:
        for k, b in sorted(data.items()):
            f.writestr(zipfile.ZipInfo(k), b, zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(name) as f:
        check(not f.testzip() and sorted(f.namelist()) == sorted(data))
        check(all(f.read(k) == v for k, v in data.items()))
    return sha(name)


def fixtures():
    # Test keys are derived solely from fixed public labels, never from a lab wallet.
    keys = [
        Ed25519PrivateKey.from_private_bytes(
            hashlib.sha256(("public-test-only-" + str(i)).encode()).digest()
        )
        for i in (0, 1)
    ]
    base = [
        TAG,
        "bilateral/1",
        digest("example"),
        *[k.public_key().public_bytes_raw().hex() for k in keys],
        digest("example-nonce"),
        "rail/1",
        "35.55",
        "1060",
    ]
    c = dict(base=base, now=1000, until=1100, limit=1000000)
    history = []
    output = "01" * 35 + "02" * 55
    for i, verb in enumerate(OPS):
        msg = base + [
            verb,
            "198000" if i else "0",
            digest(history[-1]) if i else "0" * 64,
            output if i == 3 else digest(output) if i == 4 else "",
        ]
        history.append(pack(msg + [keys[i % 2].sign(pack(msg).encode()).hex()]))
    check(journal(history, c) == 5)
    m, t = vectors()
    e = agree(m, t)
    return dict(
        introduction=c,
        frames=history,
        preimages=[pack(json.loads(x)[:-1]).encode().hex() for x in history],
        negative=[
            history[1].replace("198000", "198001"),
            history[1].replace("bilateral/1", "bilateral/2"),
            " " + history[1],
        ],
        nativeProjection=m,
        effect=e,
        unsignedBCS=raw(e),
        effectDigest=commit(e),
    )


def packet():
    fields = "tag profile deployment buyer seller nonce service input expiry operation price predecessor output signature".split()
    array = dict(
        type="array",
        minItems=14,
        maxItems=14,
        items=dict(type="string", pattern="^[A-Za-z0-9./-]{0,512}$"),
    )
    meta = dict(
        status="experimental",
        tag=TAG,
        fields=fields,
        operations=list(zip(OPS, ROLES)),
        schema=array,
        transport="pinned signed frames over private stream",
        services=["rail/1", "schedule/1"],
        sourceFreeScope="bilateral/1 only",
        unsupported=[
            "public network",
            "native admission",
            "untrusted custody",
            "cross-session spending",
        ],
    )
    files = {n: (HERE / n).read_bytes() for n in ("SPEC.md", "NATIVE.md")}
    files.update(
        {
            "registry.json": wire(meta).encode(),
            "vectors.json": wire(fixtures()).encode(),
        }
    )
    name = R / "Libra2-Genesis-v0.23.0-Implementer-Kit.zip"
    return dict(sha256=archive(name, files), path=name.name)


def references():
    files = {
        p.name: p.read_bytes()
        for p in HERE.iterdir()
        if p.is_file() and p.suffix in (".py", ".md", ".sh", ".mjs")
    }
    return archive(R / "Libra2-Genesis-v0.23.0-Reference-Kit.zip", files)


def audit():
    if (R / "boundary-proof.json").exists():
        raise ValueError("expected trial root")
    if (R / "trial").exists():
        from audit22 import replay, runpath

        root = runpath(R)
        if (root / "handoff.json").exists():
            return audit_switch(R)
        if (root / "boundary-proof.json").exists():
            from worlds_audit import worlds

            return worlds(root)
        x = replay(root, V / "blst.dylib")
        return {
            k: x[k]
            for k in [
                "epochs",
                "users",
                "paid",
                "refunds",
                "supply",
                "conflicts",
                "escrow",
                "gas",
            ]
        }
    raise ValueError("missing completed native trial")


def inventory():
    result = {}
    for p in sorted(R.rglob("*")):
        if not p.is_file() or p == R / "checksums.sha256":
            continue
        check(
            not p.is_symlink()
            and p.name not in ["secret", "keys", "pending.json", "submit"]
        )
        result[p.relative_to(R).as_posix()] = sha(p)
    return "".join(v + "  " + k + "\n" for k, v in result.items())


def execute(op):
    if op == "doctor":
        return dict(
            freeBytes=shutil.disk_usage(V).free,
            versions={
                n: sha(Path(os.environ["BIN"]) / n)
                for n in ("agent-wallet", "libra2-node", "libra2", "evolution")
            },
            node=subprocess.check_output([os.environ["NODE"], "-v"], text=True).strip(),
            python=sys.version,
        )
    if op == "build":
        files = [p for p in HERE.glob("*.py")]
        for p in files:
            compile(p.read_bytes(), p.name, "exec")
        for p in HERE.glob("*.mjs"):
            subprocess.run([os.environ["NODE"], "--check", p], timeout=45, check=True)
        return dict(python=len(files), files=source())
    if op == "baseline":
        src = W / ".genesis-v0.22.0/runs/main"
        counts = []
        for d, p in [
            (W, W / "GENESIS-v0.22.0-SHA256SUMS"),
            (src, src / "checksums.sha256"),
        ]:
            lines = p.read_text().splitlines()
            for line in lines:
                h, path = line.split("  ", 1)
                check(sha(d / path) == h, path)
            counts.append(len(lines))
        check(counts == [113, 2747])
        return counts
    if op == "independent":
        print(
            json.dumps(
                dict(
                    status="BLOCKED",
                    requires=[
                        "unfamiliar author",
                        "separate custody and physical sites",
                    ],
                )
            )
        )
        sys.exit(3)
    if op == "freeze":
        freeze()
        return sha(R / "window.json")
    if op == "packet":
        return packet()
    if op == "export":
        return references()
    if op == "audit":
        return audit()
    if op == "report":
        from report import render

        return render(R)
    if op == "seal":
        data = inventory()
        check(data)
        with (R / "checksums.sha256").open("x") as f:
            f.write(data)
        return sha(R / "checksums.sha256")
    if op == "checksums":
        check(inventory() == (R / "checksums.sha256").read_text())
        return dict(verified=sha(R / "checksums.sha256"))
    raise ValueError(op)


if __name__ == "__main__":
    print(json.dumps(execute(sys.argv[1])))
