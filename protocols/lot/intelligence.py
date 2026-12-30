"""Typed cut plans, exhaustive optimization and reversible local-model proposals."""

from audit14 import *

sys.path.insert(0, str(BASE.parent / "exchange"))
from skills import infer, MODELS
from itertools import product

FIELDS = ["mill", "yard", "reuse"]
SCHEMA = dict(
    type="object",
    additionalProperties=False,
    required=FIELDS,
    properties={k: dict(type="integer", minimum=0, maximum=4) for k in FIELDS},
)


def value(plan, x):
    require(type(plan) is dict and sorted(plan) == sorted(FIELDS))
    count = sum(plan.values())
    require(
        all(
            type(q) is int and 0 <= q <= 4 and 21 * q <= x["lengths"][k]
            for k, q in plan.items()
        )
    )
    require(count in (0, x["need"]))
    charge = sum(
        (x["rates"][k] * q + (80000 if k != "reuse" else 0))
        for k, q in plan.items()
        if q
    )
    require(charge <= x["free"])
    return (x["bounty"] if count else 0) - charge


def study():
    results = []
    for n in range(8):
        x = dict(
            lengths=dict(mill=63 if n % 2 else 42, yard=84, reuse=21 * (n % 3)),
            rates=dict(mill=70000, yard=85000, reuse=19000),
            need=3 + n % 2,
            free=350000 if n != 5 else 95000,
            bounty=330000 if n % 4 else 235000,
        )
        start = time.monotonic_ns()
        options = []
        for qs in product(range(5), repeat=3):
            proposal = dict(zip(FIELDS, qs))
            try:
                options.append((value(proposal, x), proposal))
            except ValueError:
                pass
        best, optimizer = max(options, key=lambda pair: pair[0])
        solverUs = (time.monotonic_ns() - start) // 1000
        fixed = max(u for u, p in options if not p["mill"] and not p["reuse"])
        for model in sorted(MODELS):
            msg = (
                "Maximize bounty minus charges. Plan a count per site totaling need or all zero for no trade and zero return. Each piece takes 21 length. Charge each used site rate times count plus 80000 per used site except reuse, which has no extra fee. Total charges cannot exceed free. Input "
                + json.dumps(x)
            )
            t = time.monotonic_ns()
            accepted = False
            plan = None
            tokens = 0
            reason = ""
            gross = 0
            try:
                plan, tokens = infer(model, msg, SCHEMA)
                gross = value(plan, x)
                accepted = True
            except Exception as exc:
                reason = type(exc).__name__
            us = (time.monotonic_ns() - t) // 1000
            # Shadow time valuation, 1 test octa/ms. Rejected plans abstain.
            results.append(
                dict(
                    model=model,
                    case=n,
                    inputs=x,
                    proposal=plan,
                    accepted=accepted,
                    reason=reason,
                    micros=us,
                    tokens=tokens,
                    solverUs=solverUs,
                    fixed=fixed,
                    optimizer=optimizer,
                    optimum=best,
                    gross=gross,
                    changed=gross != fixed,
                    vsFixed=gross - fixed - us / 1000,
                    vsSolver=gross - best - (us - solverUs) / 1000,
                )
            )
    write(R, "intelligence", results)
    for m in sorted(MODELS):
        z = [r for r in results if r["model"] == m]
        print(
            m,
            len(z),
            sum(r["accepted"] for r in z),
            sum(r["vsFixed"] > 0 for r in z),
            sum(r["vsSolver"] for r in z),
        )


if __name__ == "__main__":
    study()
