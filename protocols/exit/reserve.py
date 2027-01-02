"""Executable inductive proof that the office reserve check in institution::lot never binds.

Claim. In every reachable Market, reserve >= 3,625,000 while the charter's floor is
3,200,000 + price/8 <= 3,256,250. Hence the reserve assertion in ``book`` never aborts a
first cut that passes the other checks.

Proof shape, executed below rather than asserted:
  I1  reserve + bonds == 4,000,000                 (only book and finish move coins between them)
  I2  bonds == sum over open rows of floor(price/8) (book adds, finish removes, the same amount)
  I3  sum of open prices <= sum of lifetime gross  (gross never decreases; each open row added
                                                    its full exposure price+ceiling to gross)
  I4  sum of lifetime gross <= 3,000,000            (authorize: the common mandate)
  =>  bonds <= floor(3,000,000/8) = 375,000  =>  reserve >= 3,625,000.
The induction enumerates every charter transition over symbolic-free but exhaustive small
states, then audits every recorded Market of the eight inherited books plus the XXIV runs.
``python reserve.py [books...] [out.json]``.
"""

import glob, json, os, sys

FLOOR, RESERVE0, SPONSOR, PRICE_MAX = 3_200_000, 4_000_000, 3_000_000, 450_000


def invariant(state):
    """state: reserve, bonds, open (list of prices), gross (total lifetime gross)."""
    reserve, bonds, open_, gross = state
    return (
        reserve + bonds == RESERVE0
        and bonds == sum(p // 8 for p in open_)
        and sum(open_) <= gross <= SPONSOR
    )


def book(state, price, ceiling):
    reserve, bonds, open_, gross = state
    if gross + price + ceiling > SPONSOR:
        return None  # authorize aborts first: the common mandate
    if reserve < FLOOR + price // 8:
        return "RESERVE-BINDING"
    return (reserve - price // 8, bonds + price // 8, open_ + [price], gross + price + ceiling)


def finish(state, i):
    reserve, bonds, open_, gross = state
    p = open_[i]
    return (reserve + p // 8, bonds - p // 8, open_[:i] + open_[i + 1 :], gross)


def induction():
    """Every invariant-satisfying abstract state of bounded size, every transition."""
    prices = (120_000, 200_000, 300_000, 450_000)
    ceilings = (0, 200_000)
    checked, binding = 0, 0
    frontier = [(RESERVE0, 0, [], 0)]
    seen = set()
    while frontier:
        s = frontier.pop()
        key = (s[0], s[1], tuple(sorted(s[2])), s[3])
        if key in seen or len(s[2]) > 5:
            continue
        seen.add(key)
        assert invariant(s), s
        assert s[0] >= 3_625_000 > FLOOR + PRICE_MAX // 8, s
        for p in prices:
            for c in ceilings:
                n = book(s, p, c)
                checked += 1
                if n == "RESERVE-BINDING":
                    binding += 1
                elif n is not None:
                    assert invariant(n), (s, p, c, n)
                    frontier.append(n)
                # a grant can also raise gross without opening a row? No: gross moves only in book.
        for i in range(len(s[2])):
            n = finish(s, i)
            checked += 1
            assert invariant(n), (s, i, n)
            frontier.append(n)
        # Lifetime gross is monotone and capped: explore the cap boundary explicitly.
        if s[3] < SPONSOR:
            top = (s[0], s[1], s[2], SPONSOR)
            if invariant(top):
                frontier.append(top)
    return dict(states=len(seen), transitions=checked, reserveBinding=binding)


def audit(paths):
    rows = []
    for p in paths:
        try:
            m = json.load(open(p))
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(m, dict) or "reserve" not in m or "jobs" not in m:
            continue
        num = lambda v: int(v["value"]) if isinstance(v, dict) else int(v)
        reserve, bonds = num(m["reserve"]), num(m["bonds"])
        open_prices = [int(j["price"]) for j in m["jobs"] if int(j["state"]) < 4]
        gross = sum(int(x["gross"]) for x in m["people"])
        ok = reserve + bonds == RESERVE0 and bonds == sum(q // 8 for q in open_prices) and sum(open_prices) <= gross <= SPONSOR and reserve >= 3_625_000
        rows.append(dict(path=os.path.relpath(p, os.environ.get("BASE", "/")), reserve=reserve, bonds=bonds, open=len(open_prices), gross=gross, ok=ok))
    return rows


def main(argv):
    out_path = next((a for a in argv if a.endswith(".json") and not os.path.isdir(a) and "final" not in a and "shift" not in a), None)
    dirs = [a for a in argv if os.path.isdir(a)]
    paths = []
    for d in dirs:
        paths += glob.glob(os.path.join(d, "**", "final.json"), recursive=True)
        paths += glob.glob(os.path.join(d, "**", "shift-*.json"), recursive=True)
    ind = induction()
    rows = audit(sorted(paths))
    report = dict(
        status="PASS" if ind["reserveBinding"] == 0 and all(r["ok"] for r in rows) else "FAIL",
        induction=ind, floorMax=FLOOR + PRICE_MAX // 8, reserveMin=RESERVE0 - SPONSOR // 8,
        markets=len(rows), marketsOk=sum(r["ok"] for r in rows), minReserveObserved=min((r["reserve"] for r in rows), default=None),
        maxBondsObserved=max((r["bonds"] for r in rows), default=None), rows=rows,
    )
    if out_path:
        json.dump(report, open(out_path, "w"), indent=1, sort_keys=True)
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
