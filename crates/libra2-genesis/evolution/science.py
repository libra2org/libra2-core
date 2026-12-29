"""Study launcher for Genesis IX. All evidence lives outside public source."""

from pathlib import Path
from datetime import datetime, timezone
import json, os, sys, secrets, gzip, hashlib
from concurrent.futures import ProcessPoolExecutor
from science_router import DEFAULT, check
from science_review import hash_, enc, require
from science_stats import CASES, CONTRASTS, EQUAL, REGIMES, size, generate, reports
from science_search import train, forks, restore
from science_model import collect
from science_intelligence import profile, score

R = Path(os.environ["R"])
V = Path(os.environ["V"]) / "private"
ROOT = Path(__file__).resolve().parent
KEYS = V / "science-keys.json"
REG = R / "experiment-registry.json"
OPEN = R / "science-opening.json"
CAND = R / "strategy-registry.json"
RATES = R / "science-rates.json"
TIMINGS = R / "science-timings.json"
LLM = R / "science-llm.json"


def utc():
    return datetime.now(timezone.utc).isoformat()


def read(path):
    return json.loads(path.read_text())


def save(path, obj, verify=False):
    if verify or path.exists():
        require(enc(obj) == enc(read(path)))
    else:
        require(not (R / "checksums.sha256").exists())
        tmp = path.with_suffix(".new")
        tmp.write_text(
            json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n"
        )
        tmp.replace(path)


def source():
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(ROOT.glob("science*.py"))
    }


def register():
    if REG.is_file():
        d = read(REG)
        require(d["source"] == source() and d["python"] == sys.version)
        return d
    V.mkdir(exist_ok=True, parents=True)
    if not KEYS.exists():
        save(
            KEYS,
            {
                k: secrets.token_hex(32)
                for k in ("train", "validate", "pilot", "future", "hold")
            },
        )
    keys = read(KEYS)
    require(len(set(keys.values())) == 5)
    c = train(keys)
    save(CAND, c)
    power = size(keys["pilot"], c["frozen"])
    d = dict(
        source=source(),
        python=sys.version,
        utc=utc(),
        seeds={k: hash_(v) for k, v in keys.items()},
        power=power,
        frozen_registry=hash_(c),
        environments=CASES,
        algorithm=c["search"],
        schedules=REGIMES,
        costs="Equalized 18 cents per service order. Pilot per-order cents, nearest cent with one cent floor, elapsed .025/s + gas .0001 + escrow .0005/unit s + .001/economic signature. No post-outcome repricing.",
        hypothesis="Selective beats local and order-only. Formation beats selective. Challengers beat both deterministic selective and formation. Adaptive competes with central.",
        contrasts=CONTRASTS,
        family="40 two-sided Bonferroni simultaneous 95 percent bounds, including both price regimes. Equal stratum weight. Paired history means and independent history variance.",
        criteria="All lower bounds above +.50 net and -.03 delivery under both prices, except IB competitive lower bounds above -.50 and -.03. Require participation, native confirmation and safety separately.",
        planning="Eight releases with alternate horizons 4 to 12. Pilot estimates required n for 80 percent power at +1 welfare and unchanged delivery (IB parity). 50 percent variance allowance and floor of 10000 histories. Cap of 1000 per stratum. Failure to reach power precludes promotion.",
        secondary="First 16 per case, fixed 32-run resolution IV fraction plus matched central interventions. 32 independent fork roots across eight branches. Neither augments sample size.",
        stopping="Run exact committed worlds. No interim selection. On interruption retain completed blocks, regenerate partial blocks under same seed and strategy. Unrecovered errors invalidate inference.",
        issuer="Local source and seed commitments without an external timestamp.",
    )
    save(REG, d)
    print("Registered", hash_(d), power["n"], "per case", c["champion"], flush=True)
    return read(REG)


def use(verify=False):
    d = read(REG)
    require(d["source"] == source() and d["python"] == sys.version)
    keys = read(OPEN if verify else KEYS)
    require({k: hash_(v) for k, v in keys.items()} == d["seeds"])
    c = read(CAND)
    require(hash_(c) == d["frozen_registry"])
    if verify:
        require(enc(c) == enc(train(keys)))
        require(size(keys["pilot"], c["frozen"]) == d["power"])
    return d, keys, c


def intelligence(c, verify=False):
    if not LLM.exists() and not verify:
        model = collect(
            sys.argv[2], sys.argv[3], V, Path(os.environ["L"]) / "loopback.sb"
        )
        save(LLM, model)
    if not TIMINGS.exists() and not verify:
        save(TIMINGS, profile(read(LLM), c["frozen"]["signal"]))
    x = read(TIMINGS)
    clean = read(LLM)
    for raw, observed in zip(clean["rows"], x["rows"], strict=True):
        require(raw == {k: v for k, v in observed.items() if k != "timings"})
    out = score(x, c["frozen"]["signal"])
    out.update(raw=hash_(clean), observations=hash_(x))
    save(R / "intelligence-cost.json", out, verify)
    print(
        "Intelligence",
        out["identity"],
        out["comparisons"],
        out["adaptive_calls_avoided"],
    )


def evolution(c, verify=False):
    rollback = restore(c, c["champion"])
    require(rollback["parameters"] == DEFAULT)
    save(
        R / "strategy-evolution.json",
        dict(
            champion=c["champion"],
            validation=c["validation"],
            nominated=c["nominated"],
            rollback=rollback["id"],
            approved=False,
            registry=hash_(c),
            frozen=c["frozen"],
            status="research challenger only",
            default="fixed",
        ),
        verify,
    )
    print("Challenger", c["champion"], "retained", rollback["id"])


def futures(keys, c, verify=False):
    table = forks(keys["future"], c["frozen"])
    save(R / "futures.json", table, verify)
    print(
        "Prefix audit",
        table["paired_roots"],
        "roots",
        len(table["branches"]),
        "forks each",
    )


def batch(args):
    case, key, n, p, rates, verify, registry = args
    path = R / f"science-histories-{case}.json.gz"
    if verify or not path.exists():
        block = generate((case, key, n, p, rates))
        if not verify:
            tmp = path.with_suffix(".new")
            tmp.write_bytes(
                gzip.compress(
                    enc(dict(registry=registry, block=block)).encode(),
                    compresslevel=1,
                    mtime=0,
                )
            )
            tmp.replace(path)
    recorded = json.loads(gzip.decompress(path.read_bytes()))
    require(recorded["registry"] == registry and recorded["block"]["case"] == case)
    if verify:
        require(enc(recorded["block"]) == enc(block))
    return recorded["block"]


def run(d, keys, c, verify=False):
    pricing = read(RATES)
    rates = {k: pricing[k] for k in EQUAL}
    require(all(type(v) == int and 1 <= v < 100000 for v in rates.values()))
    if not verify:
        save(OPEN, keys)
    inputs = [
        (
            case,
            keys["hold"],
            d["power"]["n"],
            c["frozen"],
            rates,
            verify,
            hash_([d, pricing]),
        )
        for case in CASES
    ]
    blocks = []
    with ProcessPoolExecutor(max_workers=2) as pool:
        for result in pool.map(batch, inputs):
            blocks.append(result)
            print(result["case"], len(result["rows"]), flush=True)
    economic, dividends, bridge = reports(blocks, d, rates)
    economic["pricing"] = hash_(pricing)
    save(R / "economic-comparison.json", economic, verify)
    save(R / "cooperation-dividend.json", dividends, verify)
    save(R / "centralized-gap-analysis.json", bridge, verify)
    print(
        "Replayed" if verify else "Evaluated",
        economic["worlds"],
        "worlds",
        economic["demands"],
        "demands",
        economic["gates"],
    )


def main():
    os.umask(0o077)
    cmd = sys.argv[1]
    if cmd == "register":
        register()
        return
    verify = cmd == "verify"
    d, keys, c = use(verify)
    if cmd in ("intelligence", "verify"):
        intelligence(c, verify)
    if cmd in ("evolve", "verify"):
        evolution(c, verify)
    if cmd in ("futures", "verify"):
        futures(keys, c, verify)
    if verify:
        run(d, keys, c, True)
    elif cmd == "run":
        require(RATES.exists() and not (R / "checksums.sha256").exists())
        with (R / "science-attempts.jsonl").open("a") as log:
            print(
                enc(dict(start=utc(), registration=hash_(d), rates=hash_(read(RATES)))),
                file=log,
                flush=True,
            )
            run(d, keys, c)
            print(enc(dict(completed=utc())), file=log)
    elif cmd not in ("evolve", "intelligence", "futures"):
        raise ValueError("unknown study command")


if __name__ == "__main__":
    main()
