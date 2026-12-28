"""Genesis VII paired simulation. The real mechanisms have a separate registry."""

import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random
from statistics import NormalDist, fmean, stdev
import gzip
import json
import math
import os
import secrets
import subprocess
import sys

import policies

CASES = {
    "independent": "Independent primary and unequal supplier failure rates",
    "reversal": "A shared exposure with B moves to a random different standby",
    "regional": "One region loses B and two standbys together",
    "deterioration": "One standby deteriorates progressively across windows",
    "recovery": "An impaired standby abruptly recovers at a hidden window",
    "scarce": "One or two bonded standby slots for three simultaneous demands",
    "deadline": "Tight deadlines can defeat a successful rescue",
    "evidence": "Receipts may arrive late or remain missing through the horizon",
    "termination": "Planner restart from released history costs three service ticks",
    "symmetric": "Exchangeable suppliers, equal prices and no informative signals",
    "blackout": "Unpredictable common loss of B and every standby, or all healthy",
}
ARMS = {
    "A": "No standby",
    "B": "Fixed coverage using the v60 nominal objective on reserved primary lanes",
    "C": "Same coverage minimizing premium + 0.4 times exercise price",
    "D": "Same coverage with learned initial assignment",
    "E": "D plus one bounded advisory-driven exchange",
    "F": "Learned purchase decision on each fixed supplier assignment",
    "G": "Joint learned quantity, assignment and advisory-driven exchange",
    "H": "Evaluator-only perfect foresight",
}
# Simultaneous primary contrasts. All other learning estimates are descriptive.
CONTROL = ("B", "C")
METRICS = {"net_per_demand": (0.5, 1.0), "on_time_rate": (-0.03, 0)}
FAMILY = len(CONTROL) * len(METRICS) * (len(CASES) + 1)
Z = NormalDist().inv_cdf(1 - 0.05 / (2 * FAMILY))
POWER = 0.80
PILOT = 32
MINIMUM = 150
CAP = 1200
N = 30
SUP = policies.SUPPLIERS
SOURCE = Path(__file__).resolve()
PROPOSER = SOURCE.with_name("policies.py")
BASE = Path(os.environ.get("R", "."))
PRIVATE = Path(os.environ.get("V", ".")) / "private"
REGISTRY = BASE / "experiment-registry.json"
SEEDS = PRIVATE / "science-seeds.json"
COMPARISON = BASE / "comparison.json"
ARCHIVE = BASE / "worlds.jsonl.gz"
ATTEMPTS = BASE / "science-attempts.jsonl"


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def write_exclusive(path, obj):
    with path.open("x") as out:
        json.dump(obj, out, indent=2, allow_nan=False)
        out.write("\n")


def digest(data):
    return sha256(data).hexdigest()


def hashes():
    return {p.name: digest(p.read_bytes()) for p in (SOURCE, PROPOSER)}


def now():
    return datetime.now(timezone.utc).isoformat()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def world(seed, case):
    """Ten successive releases of three simultaneous, irrevocably cut orders."""
    r = Random(seed)
    ids = r.sample(range(100, 999), N)
    names = r.sample(SUP, 3)
    change = r.randrange(3, 8)
    for t in range(N // 3):
        if case == "scarce":
            slots = r.sample(SUP, r.randint(1, 2))
            cap = {s: int(s in slots) for s in SUP}
        else:
            cap = {s: r.choice((1, 1, 2)) for s in SUP}
        budget = r.randint(4, 7)
        # Advisory about current impairment, observable after a binding reservation.
        weak = {s: r.random() < 0.16 for s in SUP}
        signal = {s: 0.70 for s in SUP if r.random() < (0.85 if weak[s] else 0.09)}
        prices = {s: (r.randint(1, 3), r.randint(4, 9)) for s in SUP}
        if case in ("blackout", "symmetric"):
            weak = dict.fromkeys(SUP, False)
            signal = {}
            prices = dict.fromkeys(SUP, (2, 6))
        restart = 3 * int(case == "termination" and t == change)
        regional = case == "regional" and r.random() < 0.43
        blackout = case == "blackout" and r.random() < 0.48
        jobs, latent = [], {}
        for k in ids[3 * t : 3 * t + 3]:
            key = str(k)
            offers = {
                s: list(prices[s])
                for s in r.sample(SUP, 3)
                if r.random() < 0.90 or case in ("symmetric", "blackout")
            }
            jobs.append(dict(id=key, offers=offers, value=r.randint(14, 36)))
            lost = r.random() < 0.40
            hazard = dict(zip(names, (0.08, 0.27, 0.43)))
            if case == "reversal":
                # Conditional dependence reverses without announcing either identity.
                exposed = names[int(t >= change)]
                hazard[exposed] = 0.95 if lost else 0.04
            if case == "deterioration":
                hazard[names[0]] = 0.03 + t * 0.10
            if case == "recovery":
                hazard[names[2]] = 0.95 if t < change else 0.02
            if case == "symmetric":
                hazard = dict.fromkeys(SUP, 0.28)
            failed = {s: r.random() < (0.94 if weak[s] else hazard[s]) for s in SUP}
            if regional:
                lost = failed[names[0]] = failed[names[1]] = True
            if case == "blackout":
                lost = blackout
                failed = dict.fromkeys(SUP, blackout)
            receipt = {
                s: (r.choice((0, 0, 1, 2, 10)) if case == "evidence" else 0)
                for s in ("B", *SUP)
            }
            consent = {
                s: r.choices(["ok", "refused", "expired"], [0.80, 0.12, 0.08])[0]
                for s in SUP
            }
            deadline = r.choice((1, 1, 2)) if case == "deadline" else r.choice((4, 5))
            latent[key] = dict(
                lost=lost,
                failed=failed,
                receipt=receipt,
                consent=consent,
                deadline=deadline,
                restart=restart,
            )
        yield dict(
            jobs=jobs,
            capacity=cap,
            budget=budget,
            draw=r.randrange(100),
            signal=signal,
            latent=latent,
        )


def outcome(job, supplier, state):
    """Realized costs in hundredths of a model unit. No settlement by prediction."""
    fee, strike = job["offers"][supplier] if supplier else (0, 0)
    ticks = 1 + state["restart"] + state["receipt"]["B"]
    lost = state["lost"]
    limit = state["deadline"]
    called = bool(supplier and lost and ticks < limit)
    rescue = None
    if called:
        ticks += 1 + state["receipt"][supplier]
        if ticks <= limit:
            rescue = not state["failed"][supplier]
    pending = ticks > limit
    delivered = not pending and (not lost or rescue is True)
    unfinished = int(not delivered and not pending)
    # No affirmative or negative exercise label on absent or delayed evidence.
    label = [
        lost if 1 + state["restart"] + state["receipt"]["B"] <= limit else None,
        supplier,
        rescue,
    ]
    duration = min(ticks, limit)
    escrow = 5 + 2 + fee + strike + 2 * bool(supplier)
    capital = duration * escrow
    messages = 3 + 2 * bool(supplier) + 2 * called
    settlement = 10 + 8 * bool(supplier) + 10 * called
    recovery = int(called) + state["restart"]
    net = (
        100
        * (
            job["value"] * delivered
            - 2
            - 5
            - 4 * unfinished
            - fee
            - strike * (rescue is True)
        )
        - 2 * messages
        - settlement
        - capital
        - 5 * recovery
    )
    return label, dict(
        net=net,
        on_time=int(delivered),
        rescued=int(rescue is True),
        reserved=int(bool(supplier)),
        called=int(called),
        wasted=unfinished,
        unfinished=int(not delivered),
        unresolved=escrow * int(pending),
        capital_ticks=capital,
        settlement=settlement,
        recovery_ticks=recovery,
        negotiation_messages=messages,
        premium=100 * fee,
        primary_losses=int(label[0] is True),
        unobserved=int(bool(supplier) and rescue is None),
    )


def oracle(frame):
    """Independent Cartesian enumeration. No later offers or options are cheaper.

    Consent can only prevent a swap. Every attainable final portfolio was also
    feasible at the initial prices, so an omniscient initial choice dominates
    any dynamic path ending in the same portfolio.
    """
    jobs, limit = frame["jobs"], frame["capacity"]
    ids = [j["id"] for j in jobs]
    values = [
        {
            s: outcome(j, s, frame["latent"][j["id"]])[1]["net"]
            for s in ("", *j["offers"])
        }
        for j in jobs
    ]
    inquiry = 4 * sum(len(j["offers"]) for j in jobs)
    best = None
    for names in product(*values):
        if any(names.count(s) > limit[s] for s in SUP):
            continue
        premium = sum(j["offers"][s][0] for j, s in zip(jobs, names) if s)
        if premium > frame["budget"]:
            continue
        value = sum(row[s] for row, s in zip(values, names)) - inquiry * any(names)
        if best is None or value > best[0]:
            best = value, dict(zip(ids, names))
    return best


@contextmanager
def live_process():
    # Input/output separation, not a claim of OS isolation from adversarial code.
    with subprocess.Popen(
        [sys.executable, "-I", "-B", str(PROPOSER)],
        env={},
        cwd=PROPOSER.parent,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:

        def ask(**request):
            process.stdin.write(encode(request) + "\n")
            process.stdin.flush()
            return json.loads(process.stdout.readline())

        try:
            yield ask
        finally:
            process.stdin.close()
            require(process.wait() == 0, "planner process exited abnormally")


def negotiate(frame, before, after):
    affected = [k for k in before if before[k] != after[k]]
    if not affected:
        return {}, before
    # All-or-none basket. Both original and incoming owners must accept each leg.
    replies = [
        frame["latent"][k]["consent"][s]
        for k in affected
        for s in (before[k], after[k])
    ]
    counts = dict(
        proposed=1,
        negotiation_messages=4 * len(affected) + 2,
        exchange_cost=12 + 24 * len(affected),
    )
    if "expired" in replies:
        return {**counts, "expired": 1}, before
    if "refused" in replies:
        return {**counts, "refused": 1}, before
    return {**counts, "accepted": 1, "changed": len(affected)}, after


def record_forecast(stats, prediction, label):
    if label is None:
        return
    i = min(9, int(prediction * 10))
    stats["labels"] += 1
    stats["brier_sum"] += (prediction - label) ** 2
    stats[f"n{i}"] += 1
    stats[f"p{i}"] += prediction
    stats[f"y{i}"] += int(label)


def summarize(metrics):
    return dict(
        net_per_demand=metrics["net"] / (100 * N), on_time_rate=metrics["on_time"] / N
    )


def evaluate(seed, case, ask):
    trajectory = list(world(seed, case))
    histories = {a: [] for a in ARMS}
    counts = {a: Counter() for a in ARMS}
    calls = {a: [] for a in ARMS}
    forecasts = {a: Counter() for a in ARMS}
    order = Random("order/" + seed)
    for frame in trajectory:
        jobs, cap, budget = frame["jobs"], frame["capacity"], frame["budget"]
        actions = {}
        # Complete all proposals for this release before revealing any outcomes.
        for a in order.sample(policies.LIVE, len(policies.LIVE)):
            request = dict(
                arm=a,
                jobs=jobs,
                history=histories[a],
                capacity=cap,
                budget=budget,
                draw=frame["draw"],
            )
            result = ask(**request)
            first = result["assignment"]
            policies.verify(jobs, cap, budget, first)
            final = first
            proposal = None
            charges = {}
            forecast = result
            if a in "EG":
                public = [dict(j, signal=frame["signal"]) for j in jobs]
                forecast = ask(**{**request, "jobs": public, "prior": first})
                proposal = forecast["assignment"]
                policies.verify(jobs, cap, budget, proposal, policies.covered(first))
                charges, final = negotiate(frame, first, proposal)
            actions[a] = (first, final, forecast)
            counts[a].update(charges)
            m = forecasts[a]
            m["explore"] += int(result["explore"])
            m["draws"] += 1
            for estimate in result["estimates"].values():
                m["effective_support"] += estimate["weight"]
                m["posterior_sd"] += estimate["sd"]
                m["change_flags"] += estimate["reset"]
            calls[a].append(
                dict(
                    initial=first,
                    proposed=proposal,
                    final=final,
                    charges=charges,
                    chance=result["probability"],
                    predictions=[
                        forecast["predicted"][k][s] if s else None
                        for k, s in final.items()
                    ],
                    support=[result["estimates"][s]["support"] for s in SUP],
                )
            )
        bound, perfect = oracle(frame)
        actions["H"] = perfect, perfect, None
        calls["H"].append(dict(final=perfect))
        benchmark = actions["B"][0]
        frame_net = {}
        for a, (initial, final, forecast) in actions.items():
            need = policies.covered(benchmark) if a in "BCDE" else None
            policies.verify(jobs, cap, budget, initial, need)
            policies.verify(jobs, cap, budget, final, need)
            if a == "F":
                require(
                    all(not s or benchmark[k] == s for k, s in final.items()),
                    "quantity-only policy switched suppliers",
                )
            local = Counter()
            for job in jobs:
                k = job["id"]
                supplier = final[k]
                label, row = outcome(job, supplier, frame["latent"][k])
                histories[a].append(label)
                local.update(row)
                if supplier:
                    local["provider_" + supplier] += 1
                if supplier and forecast is not None:
                    record_forecast(
                        forecasts[a], forecast["predicted"][k][supplier], label[2]
                    )
            # The oracle may skip inquiries when it reserves nothing. Live B..G
            # pay for every solicitation even if they ultimately buy nothing.
            messages = (
                0
                if a == "A" or a == "H" and not any(final.values())
                else 2 * sum(len(j["offers"]) for j in jobs)
            )
            local["negotiation_messages"] += messages
            charged = calls[a][-1].get("charges", {})
            local["net"] -= 2 * (
                messages + charged.get("negotiation_messages", 0)
            ) + charged.get("exchange_cost", 0)
            frame_net[a] = local["net"]
            counts[a].update(local)
        require(
            frame_net["H"] == bound and max(frame_net.values()) == bound,
            "oracle failed attainable bound",
        )
    return dict(
        case=case,
        seed=seed,
        trace=digest(encode(trajectory).encode()),
        counts=counts,
        calibration=forecasts,
        decisions=calls,
        scores={a: summarize(m) for a, m in counts.items()},
    )


def paired(rows, reference, metric):
    diffs = [row["E"][metric] - row[reference][metric] for row in rows]
    return fmean(diffs), stdev(diffs)


def power(sd, metric):
    threshold, alternative = METRICS[metric]
    needed = sd * (Z + NormalDist().inv_cdf(POWER)) / (alternative - threshold)
    return max(2, math.ceil(needed**2))


def interval(estimate, se):
    return dict(mean=estimate, se=se, lower=estimate - Z * se, upper=estimate + Z * se)


def derive(root, case, idx):
    return digest(f"v70/{root}/{case}/{idx}".encode())


def registration():
    BASE.mkdir(parents=True, exist_ok=True)
    PRIVATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(
        not REGISTRY.exists() and not COMPARISON.exists(), "study already registered"
    )
    if not SEEDS.exists():
        write_exclusive(
            SEEDS, {k: secrets.token_hex(32) for k in ("pilot", "test", "order")}
        )
    roots = json.loads(SEEDS.read_text())
    require(len(set(roots.values())) == 3, "seed collision")
    source = hashes()
    analysis = {}
    with live_process() as ask:
        for case in CASES:
            records = [
                evaluate(derive(roots["pilot"], case, i), case, ask)["scores"]
                for i in range(PILOT)
            ]
            table = {}
            for b in CONTROL:
                for metric in METRICS:
                    mean, sd = paired(records, b, metric)
                    table[f"E-{b}/{metric}"] = dict(
                        mean=mean, sd=sd, required=power(sd, metric)
                    )
            analysis[case] = table
            print("Pilot", case, flush=True)
    sizes = {
        case: max(MINIMUM, *(x["required"] for x in table.values()))
        for case, table in analysis.items()
    }
    # Guard against instability in a 32-pair pilot. Inflate by 40% unless
    # the minimum already covers it, subject to the preregistered cap.
    n = min(
        CAP,
        max(
            MINIMUM,
            math.ceil(
                1.4
                * max(
                    row["required"]
                    for case in analysis.values()
                    for row in case.values()
                )
            ),
        ),
    )
    require(source == hashes(), "source changed during pilot")
    write_exclusive(
        REGISTRY,
        dict(
            registered_utc=now(),
            version="Genesis VII policy simulation 1",
            source=source,
            interpreter=sys.version.split()[0],
            scope="Paired synthetic windows. Enforcement measurements in native-registry.json.",
            independent_unit="One world of ten sequential releases, three demands per release",
            demands=N,
            cases=CASES,
            policies=ARMS,
            fixed_constraints=(
                "B primary and one irreversible cut per demand. Each released "
                "batch has separate budgets, bonded slots and calendars. C/D/E "
                "keep B's exact covered ids and all financial ceilings."
            ),
            training="Fixed analytic priors. Learn only from realized prior windows within world.",
            roots={k: digest(v.encode()) for k, v in roots.items()},
            pilot_worlds_per_case=PILOT,
            pilot_estimates=analysis,
            requested=sizes,
            minimum=MINIMUM,
            pilot_variance_safety_factor=1.4,
            resource_cap=CAP,
            worlds_per_case=n,
            power=POWER,
            power_calculation="ceil((pilot paired SD * (z + z_power) / (alternative - null))^2)",
            hypotheses="E beats both B and C on value and is noninferior on delivery",
            null_alternative=METRICS,
            primary="Pooled equal-weight case means, plus each case",
            alpha=0.05,
            comparisons=FAMILY,
            z=Z,
            intervals="Two-sided simultaneous Bonferroni normal intervals on paired world means",
            aggregation="Stratified pooled SE from independent per-case variances",
            promotion=(
                "All pooled lower bounds strictly exceed their null thresholds. "
                "Insufficient pilot-based or realized power blocks promotion. "
                "Also requires independent safety and matched native evidence."
            ),
            diagnostics="Other arms, regret, Brier scores, support and failure breakdown descriptive",
            stopping="Exactly the registered worlds per case, no interim or optional stopping",
            failure_rule=(
                "Record each attempt and exception. Stop on first invalid trial. "
                "Resume same committed inputs only. Preserve every completed world."
            ),
            order="Seeded permutation of world order and live arms per release",
            costs=(
                "Hundredths. Delivered value less 200 material, 500 primary, 400 waste, "
                "premium, paid exercise, 2 per message, 10 base settlement + 8 reserved "
                "+ 10 called, 1 per collateral-inclusive escrow tick, 5 per recovery tick, "
                "12 per exchange basket + 24 per changed leg even on refusal or expiry."
            ),
        ),
    )
    print("Frozen", n, "worlds per scenario", digest(REGISTRY.read_bytes()), flush=True)


def schedule(reg, roots):
    require(reg["source"] == hashes(), "registered policy or evaluator changed")
    require(
        reg["roots"] == {k: digest(v.encode()) for k, v in roots.items()},
        "commitment mismatch",
    )
    trials = [
        (case, derive(roots["test"], case, i))
        for case in CASES
        for i in range(reg["worlds_per_case"])
    ]
    pilot = {derive(roots["pilot"], case, i) for case in CASES for i in range(PILOT)}
    seeds = {seed for _, seed in trials}
    require(len(seeds) == len(trials) and not pilot.intersection(seeds), "seed overlap")
    Random(roots["order"]).shuffle(trials)
    return trials


def aggregate(counts, calibration, n, perfect):
    total = n * N

    def ratio(value, denominator):
        return value / denominator if denominator else None

    bins = [
        [calibration[f"n{i}"], calibration[f"p{i}"], calibration[f"y{i}"]]
        for i in range(10)
    ]
    providers = 3 * calibration["draws"]
    return dict(
        worlds=n,
        demands=total,
        counts=dict(counts),
        on_time_rate=counts["on_time"] / total,
        net_per_demand=counts["net"] / (100 * total),
        net_per_locked_unit_tick=ratio(counts["net"], 100 * counts["capital_ticks"]),
        utilization=ratio(counts["called"], counts["reserved"]),
        realized_success=ratio(counts["rescued"], counts["called"]),
        regret_per_demand=(perfect - counts["net"]) / (100 * total),
        observed_labels=calibration["labels"],
        brier=ratio(calibration["brier_sum"], calibration["labels"]),
        calibration_bins=bins,
        calibration_error=ratio(
            sum(abs(p - y) for _, p, y in bins), calibration["labels"]
        ),
        mean_effective_support=ratio(calibration["effective_support"], providers),
        mean_posterior_sd=ratio(calibration["posterior_sd"], providers),
        change_flags=calibration["change_flags"],
        exploratory_draws=calibration["explore"],
    )


def analyze(records, reg):
    rows = {case: [] for case in CASES}
    counts = {c: {a: Counter() for a in ARMS} for c in (*CASES, "all")}
    forecast = {c: {a: Counter() for a in ARMS} for c in (*CASES, "all")}
    for row in records:
        rows[row["case"]].append(row["scores"])
        for key in (row["case"], "all"):
            for a in ARMS:
                counts[key][a].update(row["counts"][a])
                forecast[key][a].update(row["calibration"][a])
    n = reg["worlds_per_case"]
    require(all(len(v) == n for v in rows.values()), "incomplete campaign")
    comparisons = {}
    enough = all(x <= n for x in reg["requested"].values())
    for b in CONTROL:
        for metric, (threshold, _) in METRICS.items():
            estimates = {}
            means, variances = [], []
            for case, scores in rows.items():
                mu, sd = paired(scores, b, metric)
                means.append(mu)
                variances.append(sd**2 / n)
                estimates[case] = dict(
                    **interval(mu, sd / math.sqrt(n)), required=power(sd, metric)
                )
                enough &= power(sd, metric) <= n
            estimates["all"] = interval(
                fmean(means), math.sqrt(sum(variances)) / len(means)
            )
            estimates["passes"] = estimates["all"]["lower"] > threshold
            comparisons[f"E-{b}/{metric}"] = estimates
    aggregate_rows = {
        c: {
            a: aggregate(
                counts[c][a],
                forecast[c][a],
                n * (len(CASES) if c == "all" else 1),
                counts[c]["H"]["net"],
            )
            for a in ARMS
        }
        for c in counts
    }
    return dict(
        scope="Simulation only. No native execution, signature or latency inference.",
        registry=digest(REGISTRY.read_bytes()),
        worlds=n * len(CASES),
        demands=n * len(CASES) * N,
        arm_demand_evaluations=n * len(CASES) * N * len(ARMS),
        arms=ARMS,
        cases=aggregate_rows,
        contrasts=comparisons,
        powered=enough,
        statistical_gate=(
            "INCONCLUSIVE"
            if not enough
            else "PASS" if all(x["passes"] for x in comparisons.values()) else "FAIL"
        ),
        default="B",
        promotion="Requires additional independent matched native and safety gates",
        effects="At most one result per simulated demand by construction. No duplicate-effect test.",
    )


def note(event, **fields):
    with ATTEMPTS.open("a") as out:
        out.write(encode(dict(utc=now(), event=event, **fields)) + "\n")


def campaign():
    reg = json.loads(REGISTRY.read_text())
    roots = json.loads(SEEDS.read_text())
    trials = schedule(reg, roots)
    require(not COMPARISON.exists(), "completed measurement already exists, use verify")
    checkpoints = PRIVATE / ("science-" + digest(REGISTRY.read_bytes())[:16])
    checkpoints.mkdir(exist_ok=True)
    note("start", registered=digest(REGISTRY.read_bytes()), expected=len(trials))
    i = -1
    try:
        with live_process() as ask:
            for i, (case, seed) in enumerate(trials):
                target = checkpoints / f"{i}.gz"
                if target.exists():
                    continue
                note("begin", index=i)
                result = evaluate(seed, case, ask)
                temp = target.with_suffix(".partial")
                temp.write_bytes(
                    gzip.compress(encode(result).encode(), mtime=0, compresslevel=3)
                )
                temp.replace(target)
                note("complete", index=i, sha256=digest(target.read_bytes()))
                if (i + 1) % 250 == 0:
                    print("Completed", i + 1, "/", len(trials), flush=True)
        require(reg["source"] == hashes(), "code changed during study")
        completed = {
            a["index"]: a["sha256"]
            for a in map(json.loads, ATTEMPTS.read_text().splitlines())
            if a["event"] == "complete"
        }
        temp = ARCHIVE.with_suffix(".partial")
        with temp.open("wb") as raw, gzip.GzipFile(
            filename="", fileobj=raw, mode="wb", mtime=0
        ) as out:
            for i, (case, seed) in enumerate(trials):
                block = (checkpoints / f"{i}.gz").read_bytes()
                require(digest(block) == completed[i], "checkpoint digest")
                data = gzip.decompress(block)
                row = json.loads(data)
                require(
                    (row["case"], row["seed"]) == (case, seed), "checkpoint mismatch"
                )
                out.write(data + b"\n")
        temp.replace(ARCHIVE)
        with gzip.open(ARCHIVE) as records:
            results = analyze(map(json.loads, records), reg)
        opening = BASE / "science-openings.json"
        if not opening.exists():
            write_exclusive(opening, roots)
        require(json.loads(opening.read_text()) == roots, "inconsistent seed opening")
        write_exclusive(
            COMPARISON, {**results, "worlds_sha256": digest(ARCHIVE.read_bytes())}
        )
        note("finished", status=results["statistical_gate"])
        print(results["statistical_gate"], results["worlds"], "simulated worlds")
    except BaseException as error:
        note("error", index=i, detail=repr(error))
        raise


def verify():
    reg = json.loads(REGISTRY.read_text())
    roots = json.loads((BASE / "science-openings.json").read_text())
    trials = schedule(reg, roots)
    expected = json.loads(COMPARISON.read_text())
    require(
        digest(ARCHIVE.read_bytes()) == expected.pop("worlds_sha256"), "archive changed"
    )

    # Recreate the decisions in-process, independently of the streaming worker.
    def replay():
        with gzip.open(ARCHIVE) as records:
            for i, (case, seed) in enumerate(trials):
                actual = evaluate(seed, case, policies.plan)
                require(
                    encode(actual).encode() + b"\n" == records.readline(),
                    f"world replay mismatch at {i}",
                )
                yield actual
            require(not records.read(1), "unexpected trailing world")

    require(encode(analyze(replay(), reg)) == encode(expected), "report divergence")
    print("Replayed", len(trials), "worlds and all decisions")


if __name__ == "__main__":
    os.umask(0o077)
    commands = {"register": registration, "run": campaign, "verify": verify}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=commands)
    commands[parser.parse_args().command]()
