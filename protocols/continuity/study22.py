"""Exclusive commitments for disposable deployments. No implicit retry or renewal."""

import os, sys, shutil, json, hashlib, time, secrets, subprocess as sp
from pathlib import Path
from roles import check, PRIMES, SHOPS, ACTORS, CLIENTS, cost, demand, tariff

HERE = Path(__file__).resolve().parent
V = Path(os.environ["V"])
R = Path(os.environ["R"])
BIN = Path(os.environ["BIN"])
ROOT = Path(os.environ["ROOT"])
PLAN = json.loads((HERE / "plan.json").read_bytes())
CASES = PLAN["cases"]


def put(path, obj):
    with path.open("x") as f:
        json.dump(obj, f, sort_keys=True, indent=2)
        f.flush()
        os.fsync(f.fileno())


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def identity():
    files = [
        HERE / n
        for n in (
            "lab22.py",
            "worker.py",
            "ledger22.py",
            "roles.py",
            "study22.py",
            "plan.json",
            "workshop/Move.toml",
            "workshop/sources/industry.move",
            "../industry/policy.py",
            "../stranger/native19.py",
            "../stranger/campaign.py",
            "../institution/signer.py",
            "../stranger/portable.py",
            "../../crates/libra2-genesis/src/bin/support/wallet_proof.rs",
        )
    ]
    candidates = [
        BIN / n for n in ("agent-wallet", "libra2-node", "libra2", "evolution")
    ] + [
        V / "fed/debug/agent-ops",
        V / "blst.dylib",
        ROOT / "libra2-python-sdk/examples/agent_ops.py",
        ROOT / "libra2-ts-sdk/examples/agent-ops.mts",
        Path(os.environ["NODE"]),
        Path(os.environ["LIBRA2_SIGNER_PY"]),
    ]
    check(
        len(ACTORS) == len(set(ACTORS)) <= 32 and all(p.is_file() for p in candidates)
    )
    return {
        **{str(f.relative_to(HERE)): sha(f) for f in files},
        **{p.name: sha(p) for p in candidates},
    }


def fixture():
    for i in range(100000):
        seed = f"entry-fixture-{i}"
        offers = [sum(tariff(2, cost(seed, n))) for n in PRIMES]
        cut = tariff(2, cost(seed, "entrant"))[0]
        jobs = [
            min(g["value"], g["local"]) - 20000
            for g in (demand(seed, s, CLIENTS[0]) for s in range(1, 6))
        ]
        if (
            offers[-1] < min(offers[:-1])
            and max(tariff(3, cost(seed, n))[0] for n in SHOPS) <= cut - 40000
            and jobs[0] >= offers[-1]
            and max(jobs[1:]) >= offers[-1]
            and min(demand(seed, 1, CLIENTS[1])[k] for k in ("value", "local"))
            < offers[-1] + 20000
        ):
            return seed
    raise ValueError("missing fixture")


def freeze():
    study = R / "native"
    study.mkdir()
    check(shutil.disk_usage(R).free > 30 * 1024**3)
    hashes = identity()
    entry = fixture()
    stress = secrets.token_hex(32)
    commits = {}
    for name in CASES:
        seed = (
            secrets.token_hex(32)
            if name.startswith("market")
            else (
                entry
                if name in ("stranger", "failed", "nosteward", "noheir")
                else stress
            )
        )
        folder = study / name
        folder.mkdir()
        with (folder / "input").open("x") as f:
            print(seed, file=f)
        commits[name] = hashlib.sha256(seed.encode()).hexdigest()
    put(
        study / "plan.json",
        dict(
            plan=PLAN,
            commitments=commits,
            hashes=hashes,
            start=time.time(),
            code=sp.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        ),
    )
    print("frozen", sha(study / "plan.json"))


def run(name):
    check(name in CASES)
    d = R / "native" / name
    record = json.loads((d.parent / "plan.json").read_bytes())
    check(not (R / "STOP").exists() and shutil.disk_usage(R).free > 30 * 1024**3)
    check(record["hashes"] == identity(), "candidate changed")
    check(
        record["commitments"][name]
        == hashlib.sha256((d / "input").read_text().strip().encode()).hexdigest()
    )
    index = int(name[-1]) if name.startswith("market") else CASES.index(name) % 3
    kind = "market" if name.startswith("market") else name
    start = time.time()
    with (d / "output.log").open("x") as f:
        print("launch", name, index, flush=True)
        result = sp.run(
            [sys.executable, "-B", HERE / "lab22.py", kind, str(index)],
            env=dict(os.environ, R=str(d)),
            stdout=f,
            stderr=sp.STDOUT,
        )
    put(
        d / "attempt.json",
        dict(
            start=start,
            end=time.time(),
            returncode=result.returncode,
            log=sha(d / "output.log"),
        ),
    )
    result.check_returncode()


if __name__ == "__main__":
    op, *args = sys.argv[1:]
    if op == "freeze":
        freeze()
    elif op == "doctor":
        print(json.dumps(identity(), indent=2))
    elif op == "run":
        for name in args or CASES:
            run(name)
    else:
        raise ValueError(op)
