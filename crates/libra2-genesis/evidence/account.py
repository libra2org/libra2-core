"""Reconstruct from the register, anchored profile and owner signatures. No quote flag is a purchase."""

from check import audit, load, verify
import statistics as st, math
from functools import lru_cache


def regret(frame, terms, bids):
    # Perfect-information buyer holding actually reserved primary jobs fixed.
    # One primary per lane has already been allocated. Every premium fits even
    # at its ceiling; account for both distinct four-option standby budgets.
    offers = {msg[1]: {x[0]: x for x in msg[3]} for msg, _ in bids}
    values = {j[0]: j[1] for j in frame["jobs"]}

    def gain(k, i):
        if not i:
            return 0
        _, _, premium, z = offers[i][k]
        hazard = frame["hidden"][str(k)]
        available = hazard[0] and not hazard[3] and not hazard[i - 1]
        return (values[k] + 4 - z if available else 0) - premium

    @lru_cache(None)
    def best(pos, c, d):
        if pos == len(terms):
            return 0
        k = terms[pos][0]
        return max(
            gain(k, i) + best(pos + 1, c - (i == 2), d - (i == 3))
            for i in [0, 2, 3]
            if not i or k in offers[i] and (c if i == 2 else d)
        )

    actual = sum(gain(t[0], 2 + t[4] // 16 if t[9] else 0) for t in terms)
    assert actual <= best(0, 4, 4)
    return best(0, 4, 4) - actual


def account(folder, world):
    b = audit(folder)
    priced = load(folder / "windows.json")
    assert len(priced) == 3
    events = load(folder / "proof.json")[0]["events"]
    times = load(folder / "times.json")
    assert len(events) == len(times) and times[1:] == sum(
        [frame["stages"] for frame in priced], []
    )
    stats = load(folder / "resources.json")
    duration, cpu, network = [y - x for x, y in zip(stats["begin"], stats["end"])]
    assert min(duration, cpu, network, stats["storage"]) >= 0
    held = 0
    capital = 0
    prev = stats["begin"][0]
    for e, t in zip(events, times):
        assert (
            e["revision"] == t["revision"]
            and e["packet"][0][4] == t["stage"]
            and t["end"] >= prev
        )
        capital += held * (t["end"] - prev) / 1000
        held, prev = e["escrow"], t["end"]
    capital += held * (stats["end"][0] - prev) / 1000
    assert held == b["escrow"]
    old = base = 0
    cost = [0, 0, 0, 0]
    observations = 0
    decisions = []
    elapsed = []
    benefit = penalty = 0
    cached = []
    wasted = miss = loss = 0
    trace = []
    for w, (fr, ex) in enumerate(zip(priced, world)):
        assert fr["jobs"] == ex["jobs"] and fr["tick"] == 5 * w
        assert fr["history"] == cached
        for msg, sig in fr["bids"]:
            assert msg[0] == b["deployment"] and msg[2] == w * 5
            verify(b["keys"][10 if msg[1] == 3 else msg[1]], "offer", msg, sig)
        assert [m[0][1] for m in fr["bids"]] == ex["order"]
        jobs = [j for j in b["jobs"] if j["terms"][5] == 5 * w]
        terms = [j["terms"] for j in jobs]
        assert terms == fr["proposal"]["terms"] and len(terms) == len(
            fr["proposal"]["selection"]
        )
        assert len(set(t[4] % 16 for t in terms)) == len(terms)
        assert (
            fr["begin"]
            <= fr["proposed_at"]
            <= fr["planned"]
            <= fr["approved"]
            <= fr["stages"][0]["end"]
            <= fr["stages"][-1]["end"]
            <= fr["end"]
        )
        assert fr["cash"] == events[fr["stages"][-1]["revision"] - 1]["cash"]
        assert [x[0] for x in fr["observed"]] == [
            s["stage"]
            for s in fr["stages"]
            if s["stage"] in ("finish_B", "finish_C", "handoff", "expire_cut")
        ]
        observations += len(fr["observed"])
        delay = (fr["end"] - fr["begin"]) / 1000
        complete = {}
        shift = 0
        for s in fr["stages"]:
            if s["stage"] == "apply":
                for t in events[s["revision"] - 1]["packet"][0][5]:
                    assert t[0] not in complete
                    complete[t[0]] = (s["end"] - fr["begin"]) / 1000
        for n, j in enumerate(jobs):
            t = j["terms"]
            k = t[0]
            i = 2 + t[4] // 16 if t[9] else 0
            pos = next(ix for ix, x in enumerate(ex["jobs"]) if x[0] == k)
            failed, c, d, gap = ex["hidden"][str(k)]
            paid = (
                0
                if gap
                else 1 if not failed else i if i and not (c if i == 2 else d) else 0
            )
            assert paid == j["paid"] and j["applied"] == (k in complete) == bool(paid)
            assert j["phase"] == (
                "unknown_B" if gap else "accepted" if paid else "unfinished"
            )
            if not gap:
                cached.append([w * 5, int(failed), i, int(paid > 1)])
            for owner in [1] + ([i] if i else []):
                amt = ex["cost"][owner - 1][pos]
                cost[owner] += amt
                shift += amt
            if i:
                wasted += int(not failed or gap)
            if (
                failed
                and not gap
                and not paid
                and any(
                    k in [x[0] for x in m[3]] and not (c if m[1] == 2 else d)
                    for m, _ in fr["bids"]
                    if m[1] > 1
                )
            ):
                miss += 1
            decisions.append(
                dict(
                    w=w,
                    id=k,
                    predicted=fr["proposal"]["prob"],
                    probability=fr["proposal"]["selection"][n],
                    reserved=i,
                    exercised=i if failed and not gap else 0,
                    verified=paid,
                    applied=j["applied"],
                    delay=complete.get(k),
                )
            )
        trace.append(
            dict(
                history=fr["history"],
                prob=fr["proposal"]["prob"],
                terms=terms,
                options=[
                    sum(t[9] > 0 and t[4] // 16 == i for t in terms) for i in (0, 1)
                ],
            )
        )
        loss += regret(ex, terms, fr["bids"])
        elapsed.extend(complete.values())
        on = {k for k, t in complete.items() if t <= 35}
        gross = sum(x[1] for x in ex["jobs"] if x[0] in on)
        charges = 4 * (10 - len(on)) + 0.08 * sum(
            complete.get(x[0], delay) for x in ex["jobs"]
        )
        benefit += gross
        penalty += charges
        net = gross - charges - 2 * (2 * len(terms) - len(complete)) - shift
        base += net
        old += (
            net
            - 0.08 * delay
            - 0.02 * (fr["process_cpu"][1] - fr["process_cpu"][0])
            - 0.01 * (fr["planned"] - fr["proposed_at"]) / 1000
            - 0.015 * (fr["end"] - fr["stages"][0]["end"]) / 1000
        )
    components = dict(
        time=0.08 * duration / 1000,
        cpu=0.02 * cpu,
        network=network * 2e-9,
        storage=stats["storage"] * 1e-9,
        capital=capital * 0.001,
        observations=0.02 * observations,
    )
    full = base - sum(components.values())
    owners = [
        v - start - cost[k]
        for k, (v, start) in enumerate(zip(b["cash"], [240, 30, 15, 15]))
    ]
    owners[0] += base + sum(cost)
    system = -sum(components.values())
    assert abs(sum(owners) + system + held - full) < 1e-6
    cal = [
        (x["predicted"][x["exercised"] - 1] - int(x["verified"] > 1)) ** 2
        for x in decisions
        if x["exercised"]
    ]
    return dict(
        old=old,
        full=full,
        parts=components,
        participants=owners,
        issuer=0,
        system=system,
        capital=capital,
        held=held,
        benefit=benefit,
        penalty=penalty,
        latency=elapsed,
        on=sum(x <= 35 for x in elapsed),
        applied=len(elapsed),
        released=30,
        decisions=decisions,
        trace=trace,
        brier=cal,
        regret=loss,
        missed=miss,
        wasted=wasted,
        options=sum(bool(x["reserved"]) for x in decisions),
        approval=sum(t["approval_ms"] for t in times) / 1000,
        settle=sum(t["settle_ms"] for t in times) / 1000,
    )
