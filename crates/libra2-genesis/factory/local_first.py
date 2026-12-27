"""Post-study routing, restricted to approved, locally installed algorithms."""

from sheet import *
from market import route


def plan_order(task, cache, available, stats, seed):
    key = digest("task", task)
    if key in cache and inspect(task, cache[key]):
        return "reuse", cache[key]
    base = shelf(task)
    n = inspect(task, base)
    if not n:
        return "infeasible", []
    if n == lower(task):
        return "local", base
    if not available:
        return route(task, n, "learning", stats, seed), base
    assert len(available) <= 2 and all(
        type(x) is int and x in (0, 1) for x in available
    )
    for method in available:
        candidate = solve(task, method)
        count = inspect(task, candidate)
        if 0 < count < n:
            base = candidate
            n = count
        if n == lower(task):
            break
    return "direct", base


def proposal(output, allowed, deadline_ms, model_ms):
    """Optional local advice may select registered actions only. No fields for arguments or code."""
    if type(output) != dict or set(output) != {"choice"}:
        return None
    action = output["choice"]
    if (
        type(action) != str
        or action not in ("local", "direct", "solicit", "abstain")
        or action not in allowed
    ):
        return None
    if not 0 <= model_ms < min(deadline_ms, 3000):
        return None
    return action
