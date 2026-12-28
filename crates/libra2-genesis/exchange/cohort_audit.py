"""Verify Genesis VII matched cohort evidence without importing the trial driver.

Only public run files are read. Start with R set by the launcher. Exit codes are
0 complete and verified, 1 inconsistent, 2 incomplete (including a sealed seed).
"""

from collections import Counter
from hashlib import sha256
from math import isclose, isfinite
from pathlib import Path
from random import Random
import json
import os
import re
import sys

from check import audit as authenticate
from policies import plan


ROOT = Path(os.environ["R"]).resolve()
HERE = Path(__file__).resolve().parent
SUPPLIERS = "CDE"
PRICES = {"C": [1, 9], "D": [2, 6], "E": [1, 9]}
SLOTS = dict.fromkeys(SUPPLIERS, 2)
IDS = ["0", "1", "2", "3"]
FILES = {
    "campaign.py",
    "policies.py",
    "check.py",
    "worker.py",
    "runtime.py",
    "plant.py",
}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def load(path):
    require(
        not path.is_symlink() and path.resolve().is_relative_to(ROOT), "unsafe path"
    )
    return json.loads(path.read_bytes())


def close(actual, expected, name):
    require(
        isfinite(actual) and isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-6),
        f"{name} mismatch, found {actual}, expected {expected}",
    )


def schedule(seed):
    results = []
    rng = Random(seed)
    for i in range(3):
        block = [
            ["policy", i, mode, arm]
            for mode in ("direct", "replicated", "native")
            for arm in "BCDE"
        ]
        block.extend(
            ["speed", i, "native", a]
            for a in ("serial", "parallel", "combined", "batch")
        )
        block.append(["speed", i, "direct", "batch"])
        if seed is not None:
            rng.shuffle(block)
        results.extend(block)
    return results


def workload(seed, group, index):
    """Reconstruct the frozen random draw sequence from its public opening."""
    rng = Random(f"{seed}/{group}/{index}")
    risk = dict(zip(SUPPLIERS, rng.sample([0.12, 0.42, 0.78], k=3)))
    observations = []
    for _ in range(24):
        s = rng.choice(SUPPLIERS)
        hit = rng.random() < 0.55
        observations.append([hit, s, (rng.random() > risk[s]) if hit else None])
    if index == 1:
        risk["E"], risk["C"] = risk["C"], risk["E"]
    failed = str(rng.randrange(4))
    wins = {}
    for k in IDS:
        if group == "speed":
            wins[k] = {"B": k != failed, **dict.fromkeys(SUPPLIERS, True)}
        else:
            wins[k] = {"B": rng.random() > 0.55}
            for s in SUPPLIERS:
                wins[k][s] = rng.random() > risk[s]
    alert = {
        s: round(min(1, max(0, risk[s] + rng.uniform(-0.25, 0.25))), 2)
        for s in SUPPLIERS
    }
    return observations, wins, alert


def forecasts(log, row, seed, task):
    group, index, _, arm = task
    if group == "speed":
        arm = "B"
    messages = [m for m in log if m["event"] == "forecast"]
    require(len(messages) == 1 + int(arm == "E"), "wrong forecast count")
    history = messages[0]["history"]
    wins = signal = None
    if seed:
        expected, wins, signal = workload(seed, group, index)
        require(history == expected, "changed training outcomes")
    require(len(history) == 24, "wrong training sample")
    jobs = [dict(id=k, offers=PRICES, value=30) for k in IDS]
    prior = None
    aliased = False
    if arm == "E":
        (commission,) = [
            e for e in log if e.get("op") == "commission" and e["event"] == "final"
        ]
        require(
            messages[0]["seconds"] <= commission["seconds"] <= messages[1]["seconds"],
            "advisory timing",
        )
        aliased = messages[0]["jobs"] == messages[1]["jobs"]
    for i, m in enumerate(messages):
        if i == 1:
            advisory = signal if seed else m["jobs"][0]["signal"]
            jobs = [dict(j, signal=advisory) for j in jobs]
        # The locked driver appends to the same job objects after commissioning.
        # This rewrites the initial E log on disk. Its first decision must be
        # reproducible without the later advisory and match signed terms.
        observed = m["jobs"]
        if i == 0 and aliased:
            observed = [{k: v for k, v in j.items() if k != "signal"} for j in observed]
        require(
            observed == jobs and m["history"] == history, "incorrect planner inputs"
        )
        calculated = plan(arm, jobs, history, SLOTS, 6, prior=prior)
        require(m["estimates"] == calculated["estimates"], "forecasts disagree")
        prior = calculated["assignment"]
        require(prior == m["choice"] and set(prior) == set(IDS), "selection disagrees")
        require(all(s in PRICES for s in prior.values()), "uncovered order")
        require(max(Counter(prior.values()).values()) <= 2, "slot overflow")
        require(sum(PRICES[v][0] for v in prior.values()) <= 6, "premium overflow")
    require(
        messages[0]["choice"] == row["purchase"] and prior == row["assigned"],
        "wrong initial or final selection",
    )
    return history, wins, aliased


def accounts(row, terminal, wins):
    """A direct sum over independent orders, using no ledger transition code."""
    purchase, final = row["purchase"], row["assigned"]
    jobs = terminal["jobs"]
    require([str(j["terms"][0]) for j in jobs] == IDS, "wrong job identities")
    balances = [240, 30, 15, 10, 5]
    outcomes = {}
    premiums = 0
    original = []
    for job in jobs:
        k = str(job["terms"][0])
        src, dst = purchase[k], final[k]
        n = int(k)
        fee = PRICES[src][0]
        strike = PRICES[dst][1]
        original.append(
            [n, 0, n, 0, n + 16 * SUPPLIERS.index(src), 0, 12, 6, *PRICES[src]]
        )
        require(job["terms"] == original[-1], "commission terms changed")
        target = 2 + SUPPLIERS.index(dst)
        require(
            job["supplier"] == target
            and job["price"] == strike
            and job["transferred"] == (src != dst)
            and not job["incident"],
            "invalid transfer",
        )
        # Reservation premium is earned by the original owner and survives a swap.
        premiums += fee
        balances[0] -= fee
        balances[2 + SUPPLIERS.index(src)] += fee
        paid = job["paid"]
        if wins:
            desired = 1 if wins[k]["B"] else target if wins[k][dst] else 0
            require(paid == desired, f"changed fault outcome for demand {k}")
        require(paid in (0, 1, target), "unauthorized payment")
        require(
            job["applied"] == bool(paid)
            and job["phase"] == ("accepted" if paid else "unfinished"),
            "delivery mismatch",
        )
        if paid:
            amount = 12 if paid == 1 else strike
            balances[0] -= amount
            balances[paid] += amount
        outcomes[k] = paid
    require(terminal["escrow"] == row["unresolved"] == 0, "outstanding escrow")
    require(
        sum(balances) == 300 and terminal["cash"] == row["balances"] == balances,
        "final account discrepancy",
    )
    earned = [0] + [v - base for v, base in zip(balances[1:], [30, 15, 10, 5])]
    require(terminal["retained"] == earned, "retained income discrepancy")
    delivered = sum(v != 0 for v in outcomes.values())
    require(
        row["on"] == delivered
        and row["rescued"] == sum(v > 1 for v in outcomes.values())
        and row["swap"] == sum(purchase[k] != final[k] for k in IDS),
        "wrong counts",
    )
    return outcomes, premiums, 30 * delivered - 4 * (4 - delivered) - sum(earned)


def expected_path(row, paid):
    """Schedule transactions by the actual demand IDs and registered batch size."""
    single = row["section"] == "speed" and row["arm"] != "batch"

    def issue(ids, *operations):
        if ids:
            for group in [[i] for i in ids] if single else [ids]:
                for action in operations:
                    yield action, group

    yield "open", []
    yield "admit", []
    if row["arm"] in ("serial", "parallel"):
        yield from issue(IDS, "reserve", "cut")
    else:
        yield from issue(IDS, "commission")
    changes = [k for k in IDS if row["purchase"][k] != row["assigned"][k]]
    if changes:
        yield "swap", changes
    yield from issue([k for k in IDS if paid[k] == 1], "finish_B", "apply")
    backup = [k for k in IDS if paid[k] != 1]
    if backup:
        yield "tick", []
        yield from issue(backup, "handoff")
        yield from issue([k for k in IDS if paid[k] > 1], "finish_C", "apply")
    waste = [k for k in IDS if not paid[k]]
    if waste:
        yield "tick", []
        yield from issue(waste, "expire_cut")


def price(row, facts, times, events, paid, gross):
    finals = [e for e in events if e["event"] == "final"]
    stages = list(expected_path(row, paid))
    require(len(facts) == len(times) == len(finals) == len(stages), "missing events")
    require(row["dependencies"] == len(stages) - 2, "revision count")
    previous = None
    held = gas = sigs = capital = 0
    for proof, timing, event, expected in zip(facts, times, finals, stages):
        command, signatures, _ = proof["packet"]
        op, rows = command[4:6]
        require((op, [str(t[0]) for t in rows]) == expected, "wrong command or order")
        require(
            event["op"] == timing["stage"] == op
            and proof["revision"] == timing["revision"] == event["revision"]
            and proof["escrow"] == timing["escrow"] == event["amount"],
            "timing attachment",
        )
        require(event["tick"] == proof["book"]["tick"], "wrong tick")
        require(sum(proof["cash"]) + proof["escrow"] == 300, "nonconservation")
        width = sum(timing[f + "_ms"] for f in ("approval", "submit", "finality"))
        require(
            all(timing[k] >= 0 for k in ("approval_ms", "submit_ms", "finality_ms")),
            "negative duration",
        )
        close(timing["settle_ms"], width - timing["approval_ms"], "settlement")
        if previous is not None:
            elapsed_ms = timing["end"] - previous
            require(elapsed_ms + 1e-5 >= width, "overlapping revision intervals")
            capital += held * elapsed_ms
        previous = timing["end"]
        held = proof["escrow"]
        if row["kind"] == "native":
            require(type(proof["gas"]) is int and proof["gas"] >= 0, "native gas")
            gas += proof["gas"]
        sigs += len(signatures)
        if row["kind"] == "replicated":
            sigs += len(proof["replicas"])
    capital /= 1000
    require(row["gas"] == gas and row["signatures"] == sigs, "gas or signatures")
    close(row["capital"], capital, "escrow seconds")
    close(row["capital_per"], capital / max(1, row["on"]), "capital per delivery")
    for field, key in [
        ("approval", "approval_ms"),
        ("submission", "submit_ms"),
        ("finality", "finality_ms"),
    ]:
        close(row[field], sum(t[key] for t in times), field)
    close(
        row["full_seconds"],
        sum(row[k] for k in ("setup", "seconds", "verification")),
        "wall time",
    )
    require(
        min(row["setup"], row["seconds"], row["verification"], row["planning_ms"]) >= 0,
        "negative timing",
    )
    require(
        row["seconds"] * 1000
        >= times[-1]["end"]
        - times[1]["end"]
        - 1000
        * (
            next(e["seconds"] for e in events if e["event"] == "active")
            - finals[1]["seconds"]
            + 0.1
        ),
        "shortened demand clock",
    )
    # Only relative log timestamps are persisted. Millisecond intervals below are
    # diagnostic rather than identical to the unrecorded start and end samples.
    (active,) = [e for e in events if e["event"] == "active"]
    (audited,) = [e for e in events if e["event"] == "audited"]
    require(
        active["mechanism"] == row["kind"] and audited["cash"] == row["balances"],
        "wrong activation or audit",
    )
    residual = dict(
        demand=row["seconds"] - (finals[-1]["seconds"] - active["seconds"]),
        full=row["full_seconds"] - audited["seconds"],
    )
    require(max(map(abs, residual.values())) < 1, "large elapsed time discrepancy")
    modeled = (25 * row["full_seconds"] + gas / 10 + capital / 2 + sigs) / 1000
    close(row["cost"], modeled, "modeled charges")
    close(row["net"], (gross - modeled) / 4, "net per demand")
    return dict(
        gas=gas,
        signature_count=sigs,
        capital=capital,
        cost=modeled,
        gross=gross,
        net=(gross - modeled) / 4,
        elapsed_log_residual_seconds=residual,
    )


def trial(index, task, seed):
    row = load(ROOT / f"trial-{index:02}.json")
    require(
        [row[k] for k in ("section", "world", "kind", "arm")] == task
        and row["orders"] == 4,
        "wrong scheduled task",
    )
    require(re.fullmatch(r"x-cohort-[0-9]+", row["folder"]), "unexpected deployment")
    folder = ROOT / row["folder"]
    require(
        not folder.is_symlink() and not any(f.is_symlink() for f in folder.iterdir()),
        "indirect evidence",
    )
    # Verify deployment-specific credentials, signed effects, replica attestations
    # and journals with the standard external verifier before independent pricing.
    terminal = authenticate(folder)
    proof = load(folder / "proof.json")
    anchor = proof[0]["anchor"]
    if row["kind"] == "native":
        require(anchor["chain"] == 4, "wrong consensus")
    else:
        require(
            anchor["chain"] == 0 and anchor["mechanism"] == row["kind"],
            "wrong conventional ledger",
        )
    events = load(folder / "events.json")
    history, wins, aliased = forecasts(events, row, seed, task)
    paid, premiums, gross = accounts(row, terminal, wins)
    metrics = price(
        row, proof[0]["events"], load(folder / "times.json"), events, paid, gross
    )
    if row["section"] == "speed":
        require(row["on"] == 4 and row["rescued"] == 1, "unexpected speed workload")
    signature = [row["purchase"], row["assigned"], paid, row["balances"]]
    return (
        dict(
            index=index,
            folder=row["folder"],
            task=task,
            paid=paid,
            initial_forecast_log_aliased=aliased,
            balances=row["balances"],
            actual_premium=premiums,
            final_supplier_premium=sum(PRICES[s][0] for s in row["assigned"].values()),
            **metrics,
        ),
        terminal["deployment"],
        history,
        signature,
    )


def run(report):
    reg = load(ROOT / "native-registry.json")
    require(reg["n"] == 3 and reg["demands"] == 4, "wrong study size")
    require(set(reg["source"]) == FILES, "changed registration scope")
    for name, fingerprint in reg["source"].items():
        archive = ROOT / "registered-source" / name
        source = archive if archive.exists() else HERE / name
        if sha256(source.read_bytes()).hexdigest() != fingerprint:
            report["errors"].append(f"registered source changed: {name}")
    tasks = reg["schedule"]
    opening = ROOT / "cohort-opening.json"
    seed = load(opening) if opening.exists() else None
    if seed is None:
        report["missing"].append(opening.name)
        require(sorted(tasks) == sorted(schedule(None)), "incomplete registration")
    else:
        require(
            sha256(seed.encode()).hexdigest() == reg["seed_commitment"],
            "incorrect seed opening",
        )
        require(schedule(seed) == tasks, "trial order changed")
        report["opened"] = True

    expected = {f"trial-{i:02}.json" for i in range(len(tasks))}
    actual = {p.name for p in ROOT.glob("trial-*.json")}
    require(not actual - expected, "unregistered trial")
    report["missing"].extend(sorted(expected - actual))
    pins = set()
    cohorts = {}
    histories = {}
    losses = {}
    pair = {}
    for i, task in enumerate(tasks):
        if f"trial-{i:02}.json" not in actual:
            continue
        try:
            record, pin, history, identity = trial(i, task, seed)
            require(pin not in pins, "reused deployment")
            pins.add(pin)
            group = tuple(task[:2])
            require(
                histories.setdefault(group, history) == history, "mismatched histories"
            )
            failed = {k for k, v in record["paid"].items() if v != 1}
            require(
                losses.setdefault(group, failed) == failed, "mismatched primary loss"
            )
            if task[0] == "policy" and task[3] in ("D", "E"):
                require(
                    pair.setdefault(group, identity[0]) == identity[0],
                    "initial E decision differs from D",
                )
            key = (group, task[3] if task[0] == "policy" else "speed")
            require(
                cohorts.setdefault(key, identity) == identity,
                "mismatched assignments, payouts or balances",
            )
            report["checked"].append(record)
        except FileNotFoundError as exc:
            report["missing"].append(f"trial {i}, missing {Path(exc.filename).name}")
        except Exception as exc:
            report["errors"].append(f"trial {i}: {type(exc).__name__} {exc}")
    for f in sorted(ROOT.glob("interrupt-*.json")):
        match = re.fullmatch(r"interrupt-(\d\d)-([012])\.json", f.name)
        require(match, "unexpected interruption index")
        index, attempt = map(int, match.groups())
        item = load(f)
        require(item["task"] == tasks[index], "interrupted task mismatch")
        if attempt == 2:
            require(f"trial-{index:02}.json" not in actual, "retry limit exceeded")
        book = item.get("book")
        if book:
            require(sum(book["cash"]) + book["escrow"] == 300, "interrupted balances")
        report["interruptions"].append(
            dict(
                index=index,
                attempt=attempt,
                folder=item["folder"],
                seconds=item["seconds"],
                last_observed_escrow=book["escrow"] if book else None,
                last_observed_rev=book["rev"] if book else None,
                minimum_time_cost=0.025 * item["seconds"],
            )
        )
    report["matched_sets"] = len(cohorts)
    report["premium_differences"] = [
        r["index"]
        for r in report["checked"]
        if r["actual_premium"] != r["final_supplier_premium"]
    ]
    report["aliased_forecasts"] = [
        r["index"] for r in report["checked"] if r["initial_forecast_log_aliased"]
    ]
    if report["aliased_forecasts"]:
        report["warning"] = (
            "Later signals appear on initial E forecast logs due to shared "
            "mutable job objects. Replay uses unsignaled initial jobs and validates signed "
            "commissions. Historical log alone cannot prove planner input chronology."
        )
    report["registered_trials"] = len(tasks)


def main():
    report = dict(
        checked=[],
        missing=[],
        errors=[],
        opened=False,
        interruptions=[],
        boundary=(
            "Public evidence only. Authenticated books and receipts, "
            "independent pricing and payout sums. Native database rereads "
            "are separate. Full wall times are reported clocks checked "
            "against relative log times. Interruptions are recorded "
            "separately and excluded from registered completed-cell costs."
        ),
    )
    try:
        run(report)
    except FileNotFoundError as exc:
        report["missing"].append(Path(exc.filename).name)
    except Exception as exc:
        report["errors"].append(f"{type(exc).__name__} {exc}")
    code = 1 if report["errors"] else 2 if report["missing"] else 0
    report["status"] = ["PASS", "FAIL", "INCOMPLETE"][code]
    target = ROOT / "cohort-check.json"
    require(not target.is_symlink(), "indirect destination")
    if sys.argv[1:] == ["--verify"]:
        require(load(target) == report, "recorded cohort report changed")
    else:
        target.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(
        report["status"],
        len(report["checked"]),
        "checked,",
        len(report["missing"]),
        "missing,",
        len(report["interruptions"]),
        "interruptions",
        report["errors"],
    )
    return code


if __name__ == "__main__":
    sys.exit(main())
