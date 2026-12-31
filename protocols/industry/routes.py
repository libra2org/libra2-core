"""Supplementary matched simulation of optionality. No campaign observations."""

from itertools import product
from policy import check


def simulation():
    # Two cuts fit the same order. The open tolerance allows either backup.
    # Outcomes are common to every policy. No next-shift information at decision time.
    results = []
    for pattern, losses in (
        ("calm", set()),
        ("intermittent", {0, 2, 5, 8}),
        ("cluster", {3, 4, 5, 6}),
    ):
        for mode, standby in product(
            ("cheapest", "expected", "adaptive"), (False, True)
        ):
            attempts = misses = premiums = switches = failed = surplus = 0
            for shift in range(12):
                # Smoothing prior 1/10, otherwise only previous local observations.
                p, q = {
                    "expected": (1, 10),
                    "cheapest": (0, 1),
                    "adaptive": (1 + misses, 10 + attempts),
                }[mode]
                # A successful switch saves 240k. Standby costs 16k each shift.
                wide = standby and 240000 * p > 16000 * q
                if wide:
                    premiums += 16000
                outage = shift in losses
                switches += int(wide and outage)
                failed += int(not wide and outage)
                attempts += 1
                misses += int(outage)
                surplus += -120000 if outage and not wide else 120000
            check(switches + failed == len(losses))
            results.append(
                dict(
                    scenario=pattern,
                    policy=mode,
                    permitted=standby,
                    completed=12 - failed,
                    substitutions=switches,
                    premiums=premiums,
                    surplus=surplus - premiums,
                )
            )
    return results


if __name__ == "__main__":
    import json

    print(json.dumps(simulation(), indent=2))
