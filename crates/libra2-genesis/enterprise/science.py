"""Genesis VIII. Matched finite-capital histories and a fail-closed replay."""

import gzip, math, hashlib, json, secrets, sys, os
from datetime import datetime, timezone
from statistics import NormalDist, fmean, variance
from pathlib import Path
from collections import Counter
from science_plan import CELLS, admission
from science_engine import CASES, market, run, upper
from science_replay import require, audit, memory, append, projection
from science_model import collect, score

R = Path(os.environ.get("R", "."))
PRIVATE = Path(os.environ.get("V", ".")) / "private"
REG = R / "experiment-registry.json"
SEED = PRIVATE / "science-v8.json"
OPENING = R / "science-opening.json"
COMPARE = R / "economic-comparison.json"
LEARN = R / "learning-results.json"
LLM = R / "science-local.json"
SPEC = Path(__file__).resolve().parent
NAMES = {
    "A": "Independent direct local",
    "B": "Central local versus trade optimizer",
    "C": "Per order, C fixed",
    "D": "Per order with exchange",
    "E": "Standing optimized",
    "F": "Standing online only",
    "G": "Standing hybrid",
    "H": "Relaxed perfect information",
    "fresh": "G without recovered memory",
    "rules": "E threshold instead of optimizer",
    "priced": "E with extra simulated settlement costs",
}
NAMES.update(
    {
        k: "Standing, advisory, exchange, learning = " + k[1:]
        for k in CELLS
        if k.startswith("x")
    }
)
PAIRS = ("ED", "EA", "EB", "GE", "FE")
ENDPOINTS = {"net": [0.50, 1.0], "on": [-0.03, 0.0]}
LEVEL = NormalDist().inv_cdf(1 - 0.05 / (2 * len(PAIRS) * len(ENDPOINTS)))
PILOT = 32
POWER = 0.80
MINN = 300
CAP = 900


def pack(x):
    return json.dumps(x, sort_keys=True, allow_nan=False, separators=(",", ":"))


def digest(x):
    return hashlib.sha256(pack(x).encode()).hexdigest()


def when():
    return datetime.now(timezone.utc).isoformat()


def load(f):
    return json.loads(f.read_bytes())


def emit(f, x):
    if f.exists():
        require(pack(x) == pack(load(f)))
        return
    temp = f.with_suffix(".tmp")
    temp.write_text(json.dumps(x, sort_keys=True, indent=2, allow_nan=False) + "\n")
    temp.replace(f)


def sources():
    return {
        x.name: hashlib.sha256(x.read_bytes()).hexdigest()
        for x in sorted(SPEC.glob("science*.py"))
    }


def unit(arm, metric):
    return arm[metric] / arm["demands"] / (100 if metric == "net" else 1)


def gap(rows, pair, metric):
    a, b = pair
    return [unit(row[a], metric) - unit(row[b], metric) for row in rows]


def size(pilot):
    stats = {}
    base = (LEVEL + NormalDist().inv_cdf(POWER)) ** 2
    for pair in PAIRS:
        stats[pair] = {}
        for metric, (gate, truth) in ENDPOINTS.items():
            var = fmean(variance(gap(pilot[c], pair, metric)) for c in CASES)
            need = math.ceil(base * var / (len(CASES) * (truth - gate) ** 2))
            stats[pair][metric] = dict(pooled_variance=var, raw_n_per_case=need)
    n = max(
        MINN,
        math.ceil(
            1.5
            * max(v["raw_n_per_case"] for row in stats.values() for v in row.values())
        ),
    )
    return dict(details=stats, n=min(CAP, n), required=n, powered=n <= CAP)


def seed(root, case, i):
    return int(digest([root, case, i]), 16)


def pilot(root):
    out = {}
    for c in CASES:
        out[c] = []
        for i in range(PILOT):
            mkt = market(c, seed(root, c, i))
            rows = {}
            for a in "ABDEFG":
                m, tape, _ = run(a, mkt)
                audit(tape, m, mkt)
                rows[a] = m
            out[c].append(rows)
    return size(out), digest(out)


def register():
    if REG.exists():
        config()
        return
    PRIVATE.mkdir(parents=True, exist_ok=True)
    if not SEED.exists():
        emit(SEED, dict(pilot=secrets.token_hex(32), hold=secrets.token_hex(32)))
    keys = load(SEED)
    require(keys["pilot"] != keys["hold"])
    power, hash_ = pilot(keys["pilot"])
    design = dict(
        version="VIII-cash-1",
        source=sources(),
        python=sys.version,
        hypotheses="E improves welfare over D, A and B. G and F improve on E. No change or a subthreshold gain retains the default.",
        factors=["standing offer", "advisory", "exchange", "learned observations"],
        cells=CELLS,
        arms=NAMES,
        registration_utc=when(),
        commitments={k: digest(v) for k, v in keys.items()},
        generation="science_engine.market, SHA256(root,scenario,index). Every arm sees the same synthetic demand and releases. One account set across all shifts.",
        cases=CASES,
        pilot_per_case=PILOT,
        pilot_hash=hash_,
        power=power,
        model_responses=digest(load(LLM)) if LLM.exists() else None,
        sample="Max pilot requirement, 50 percent variance allowance. At least 300 and at most 900 histories per stratum. Paired power by normal approximation.",
        response="Equal stratum weight and equal weight per history within strata. Net in modeled units per released demand, on in proportions.",
        paired_contrasts=PAIRS,
        endpoints=ENDPOINTS,
        target_power=POWER,
        family="Two-sided simultaneous 95% normal bounds, Bonferroni over 10 pooled paired tests. Auxiliary cell contrasts are descriptive.",
        critical=LEVEL,
        promotion="Require lower bounds above 0.5 and -0.03 for every applicable comparator. Require no negative founding member utility, matching native evidence, replay and safety separately.",
        training="Only own released outcomes in each world. No transfer across histories. Local model uses an isolated, fixed 16-decision challenge.",
        stopping="Exactly n per environment, no interim selection. Resume unchanged batches. Unrecovered runner or accounting failures void inference. Failed negotiations and operations charged. No physical latency charged for rerunning deterministic analysis.",
        units="Ledger integers, separate utility in hundredths, holding cost 1 hundredth per locked unit per synthetic second. Model tick = 1 synthetic second.",
        economic_costs=dict(
            supplier=400,
            verification=60,
            integration=60,
            option_admin=12,
            refusal_surcharge=12,
            recover=28,
            failed_material=60,
            restart=14,
            close=80,
            settlement=[5, 18, 57],
            negotiation="case rate, or 16 while standing",
            coordination=[6, 8, 12],
        ),
    )
    emit(REG, design)
    print(
        "Registered",
        power["n"],
        "worlds/stratum,",
        len(CASES),
        "strata.",
        digest(design),
    )


def config():
    d = load(REG)
    require(d["source"] == sources() and d["python"] == sys.version)
    return d


def model():
    if LLM.exists():
        row = load(LLM)
    else:
        folder = (
            sys.argv[2] if len(sys.argv) > 2 else str(Path.home() / ".ollama/models")
        )
        exe = sys.argv[3] if len(sys.argv) > 3 else "/usr/local/bin/ollama"
        row = collect(folder, exe, PRIVATE, str(Path(os.environ["L"]) / "loopback.sb"))
        emit(LLM, row)
    print(
        row["model"],
        row["runtime"],
        len(row["rows"]),
        "proposals",
        round(row["runtime_ms"]),
        "ms",
    )


def bounds(data, pair, metric):
    strata = [gap(rows, pair, metric) for rows in data.values()]
    value = fmean(fmean(x) for x in strata)
    error = math.sqrt(sum(variance(x) / len(x) for x in strata)) / len(strata)
    low = value - LEVEL * error
    high = value + LEVEL * error
    return dict(effect=value, lower=low, upper=high, passes=low > ENDPOINTS[metric][0])


def evaluate(rows, a):
    demand = sum(r[a]["demands"] for r in rows)
    total = Counter()
    for row in rows:
        total.update(row[a])
    net = fmean(unit(r[a], "net") for r in rows)
    on = fmean(unit(r[a], "on") for r in rows)
    if a == "H":
        return dict(
            net=net,
            on=on,
            relaxed=True,
            totals={
                k: total[k]
                for k in ("net", "on", "delivered", "demands", "gross", "compute")
            },
        )

    def ratio(x, y):
        return x / y if y else None

    # The break-even estimate prices the same bids under independent supply.
    standing = [r for r in rows if r[a]["formed"]]
    avoided = sum(
        r["D"]["negotiation"]
        + r["D"]["coordination"]
        - r[a]["negotiation"]
        - r[a]["coordination"]
        for r in standing
    )
    hurdle = sum(r[a]["formation"] + r[a]["closure"] for r in standing)
    count = sum(r[a]["requests"] for r in standing)
    breakeven = (
        hurdle / len(standing) * count / avoided if avoided > 0 and count else None
    )
    d = dict(
        net=net,
        on=on,
        totals=dict(total),
        regret=fmean(unit(r["H"], "net") for r in rows) - net,
        turnover=total["revenue"] / (16 * len(rows)),
        utilization=total["accepted"] / demand,
        max_locked=max(r[a]["max_locked"] for r in rows),
        max_drawdown=max(r[a]["drawdown"] for r in rows),
        forecast_mse=ratio(total["forecast_sq"], total["labels"] * 10000),
        supplier_hhi=ratio(total["C"] ** 2 + total["D"] ** 2, total["accepted"] ** 2),
        break_even_solicitations=breakeven,
        individual={},
    )
    for member in "ABCDEFG":
        vals = [r[a]["utility_" + member] for r in rows]
        d["individual"][member] = dict(
            mean=fmean(vals) / 100,
            losses=sum(x < 0 for x in vals),
            min=min(vals) / 100,
            max=max(vals) / 100,
        )
    return d


def compare(data, d, accounting):
    rows = [r for values in data.values() for r in values]
    pooled = {a: evaluate(rows, a) for a in NAMES}
    by_case = {k: {a: evaluate(values, a) for a in NAMES} for k, values in data.items()}
    contrasts = {
        pair: {metric: bounds(data, pair, metric) for metric in ENDPOINTS}
        for pair in PAIRS
    }
    result = {}
    for name, primary, candidate in [
        ("enterprise", ["EA", "EB", "ED"], "E"),
        ("hybrid", ["GE"], "G"),
        ("learning", ["FE"], "F"),
    ]:
        clears = all(
            all(x["passes"] for x in contrasts[pair].values()) for pair in primary
        )
        result[name] = dict(
            clears_economic_bounds=clears,
            powered=d["power"]["powered"],
            negative_member_histories=pooled[candidate]["totals"]["negative_member"],
            promoted=False,
            reason="Separate native and safety review mandatory even for a positive simulation.",
        )
    ff = {}
    for i, flag in enumerate(d["factors"]):
        subset = [
            a for a in CELLS if len(a) == 1 and a not in "AB" or a.startswith("x")
        ]
        require(len(subset) == 16)
        ff[flag] = {
            k: sum((2 * CELLS[a][i] - 1) * pooled[a][k] for a in subset) / 8
            for k in ENDPOINTS
        }
    deltas = {
        label: {m: pooled[x][m] - pooled[y][m] for m in ENDPOINTS}
        for label, x, y in [
            ("recovered_memory", "G", "fresh"),
            ("optimization", "E", "rules"),
            ("modeled_enforcement", "priced", "E"),
            ("advisory_with_learning", "G", "F"),
            ("learning_given_advisory", "G", "E"),
            ("reorganization", "D", "C"),
        ]
    }
    return dict(
        registry=digest(d),
        arms=NAMES,
        worlds=len(rows),
        demands=pooled["A"]["totals"]["demands"],
        evaluations=pooled["A"]["totals"]["demands"] * len(NAMES),
        economics="Modeled welfare per released demand averaged across independent histories. Native outcomes require separate evidence.",
        pooled=pooled,
        by_case=by_case,
        simultaneous=contrasts,
        main_effects=ff,
        descriptive=deltas,
        promotion=result,
        accounting=accounting,
        default="fixed",
    )


def trial(case, i, opening):
    mkt = market(case, seed(opening, case, i))
    out = {}
    movements = 0
    hashes = {}
    examples = {}
    for a in CELLS:
        m, tape, detail = run(a, mkt, detail=i == 0)
        movements += audit(tape, m, mkt)
        hashes[a] = digest(tape)
        if detail:
            obs = memory(detail, mkt, a)
            journal = []
            for event in obs:
                journal = append(journal, event, event)
            require(projection(journal) == obs)
            examples[a] = dict(observations=journal, detail=detail, postings=tape)
        out[a] = m
    out["H"] = upper(mkt)
    require(all(m["net"] <= out["H"]["net"] for m in out.values()))
    return dict(
        metrics=out, digest=digest([mkt, hashes]), moves=movements, examples=examples
    )


def execute(verify):
    d = config()
    keys = load(OPENING if verify else SEED)
    require({k: digest(v) for k, v in keys.items()} == d["commitments"])
    power, h = pilot(keys["pilot"])
    require(power == d["power"] and h == d["pilot_hash"])
    # Publication of the held-out seed only begins after external conformance.
    gate = load(R / "economic-reconciliation.json")
    require(gate["status"] == "PASS" and gate["discrepancies"] == [])
    require(
        gate["premium_vested"] == 1
        and gate["replacement_quote"] == 3
        and gate["reclaimed"] == 0
    )
    t = gate["traces"]
    require(
        t["native"]["postings"]
        == t["direct"]["postings"]
        == t["replicated"]["postings"]
    )
    if not verify:
        emit(OPENING, keys)
    data = {}
    registry = digest(d)
    movements = 0
    paths = {}
    trained = {}
    for case in CASES:
        path = R / f"science-{case}.json.gz"
        n = power["n"]
        if verify or not path.exists():
            block = [trial(case, i, keys["hold"]) for i in range(n)]
            if not verify:
                tmp = path.with_suffix(".temp")
                tmp.write_bytes(
                    gzip.compress(
                        pack(dict(registry=registry, block=block)).encode(),
                        compresslevel=2,
                        mtime=0,
                    )
                )
                tmp.replace(path)
        read = json.loads(gzip.decompress(path.read_bytes()))
        require(read["registry"] == registry and len(read["block"]) == n)
        if verify:
            require(pack(read["block"]) == pack(block))
        paths[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        data[case] = [row["metrics"] for row in read["block"]]
        movements += sum(row["moves"] for row in read["block"])
        trained[case] = admission_summary(case, keys, n)
        print(case, n, flush=True)
    report = compare(
        data,
        d,
        dict(
            conformance=digest(gate),
            reconstructed_rows=movements,
            commitments=paths,
            scope="All live-arm postings replayed by a second implementation from disjoint totals. Full journals and memory in the first world of each case.",
        ),
    )
    challenger = load(LLM) if d["model_responses"] else None
    if challenger:
        require(digest(challenger) == d["model_responses"])
    results = dict(
        rebuilt=report["descriptive"],
        main_effects=report["main_effects"],
        formation=trained,
        challenger=(
            None
            if not challenger
            else dict(
                totals=score(challenger["rows"]),
                model=challenger["model"],
                responses=digest(challenger),
                runtime_ms=challenger["runtime_ms"],
                manifest=challenger["manifest"],
            )
        ),
        promotion=report["promotion"],
        scope="Separate local-model exercise, not a standing policy or a native order.",
    )
    if verify:
        require(load(COMPARE) == report and load(LEARN) == results)
    else:
        emit(COMPARE, report)
        emit(LEARN, results)
    print(
        "Replayed" if verify else "Evaluated",
        report["worlds"],
        "worlds",
        movements,
        "records",
    )
    print({a: round(report["pooled"][a]["net"], 4) for a in "ABCDEFGH"})


def admission_summary(case, keys, n):
    out = {}
    for policy in ("cheap", "expected", "robust"):
        counts = Counter()
        for i in range(n):
            spec, _ = market(case, seed(keys["hold"], case, i))
            _, chosen = admission(*spec, policy)
            counts[chosen["team"] if chosen else "outside"] += 1
        out[policy] = dict(counts)
    return out


if __name__ == "__main__":
    os.umask(0o077)
    cmd = sys.argv[1]
    if cmd == "register":
        register()
    elif cmd == "model":
        model()
    elif cmd == "verify":
        execute(True)
    elif cmd == "run":
        require(not (R / "checksums.sha256").exists())
        log = R / "science-attempts.jsonl"
        with log.open("a") as f:
            print(
                pack(dict(start=when(), registry=digest(config()))), file=f, flush=True
            )
            require(not (R / "checksums.sha256").exists())
            execute(False)
            print(pack(dict(completed=when(), report=digest(load(COMPARE)))), file=f)
    else:
        raise ValueError("unknown study command")
