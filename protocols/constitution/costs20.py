"""Matched replay of recorded XIX buyer choices. Never impute an absent quote."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

INPUTS = {
    "competition.json": "89f4daf24cf81330b395659ca8e52c4c589fa4065fdf4789ab11cb069f57d7ad",
    "outcomes.json": "c0a7b59a450f00da94032b17c55c61a846aba533c388940452b7552d2ad88824",
}


def check(ok):
    if not ok:
        raise ValueError("inconsistent input or replay")


def hhi(sales, common=False):
    grouped = Counter()
    for provider, amount in sales.items():
        check(type(amount) is int and amount >= 0)
        owner = "incumbents" if common and provider in ("north", "south") else provider
        grouped[owner] += amount
    total = sum(grouped.values())
    return (
        round(sum(x * x for x in grouped.values()) / (total * total), 6)
        if total
        else None
    )


def choices(rows, fee, pass_through=True, budget=None):
    check(type(fee) is int and fee >= 0)
    paid = []
    for row in rows:
        quotes = row["quote"]
        check(all(type(v) is int and v > 0 for v in quotes.values()))
        offers = []
        for provider, bid in quotes.items():
            gross = bid + fee - 10000 if pass_through else bid
            if fee < gross <= row["ceiling"] and (
                budget is None or 120000 <= gross <= min(450000, budget)
            ):
                offers.append((gross, provider))
        if offers:
            gross, who = min(offers)
            paid.append((row["period"], who, gross))
            if budget is not None:
                budget -= gross
    return paid


def burden(cost, n):
    return (cost + n - 1) // n if n else None


def run(data, observed):
    rows = data["decisions"]
    check(data["pin"] == observed["pin"] and observed["status"] == "PASS")
    check(
        [x["period"] for x in rows] == list(range(12))
        and all(x["buyer"] == "client" for x in rows)
    )
    check(len({x["id"] for x in rows}) == 12)
    solved = choices(rows, 10000)
    check(
        solved
        == [
            (r["period"], r["winner"], r["quote"][r["winner"]])
            for r in rows
            if r["winner"]
        ]
    )
    payments = observed["payments"]
    check(
        len(payments) == observed["paid"]
        and sum(p["price"] for p in payments) == observed["gross"]
    )
    actual = {
        p["job"]: (p["hash"], p["seller"], p["price"])
        for p in payments
        if p["buyer"] == "client"
    }
    check(
        actual
        == {
            r["id"]: (r["hash"], r["winner"], r["quote"][r["winner"]])
            for r in rows
            if r["winner"]
        }
    )
    registry, steward = [
        observed["roles"][role]["gas"] for role in ("registry", "steward")
    ]
    office = registry + steward
    subsidy = observed["subsidyPerUser"] * 4
    n = len(payments)
    check(observed["fees"] == n * 10000)

    def scenario(fee, pass_through=True, budget=None, allow_outside=True):
        matched = (
            rows
            if allow_outside
            else [
                dict(r, quote={k: v for k, v in r["quote"].items() if k != "outside"})
                for r in rows
            ]
        )
        paid = choices(matched, fee, pass_through, budget)
        revenues = Counter()
        for _, winner, gross in paid:
            revenues[winner] += gross - fee
        count = len(paid)
        return dict(
            paid=count,
            abstained=len(rows) - count,
            totalBuyerCost=sum(revenues.values()) + fee * count,
            providerNet=dict(revenues),
            hhi=hhi(revenues),
            hhiIfIncumbentsCommon=hhi(revenues, True),
            feeRevenue=count * fee,
            vsHistoricalOfficeGas=count * fee - office if fee else None,
            paidPeriods=[r[0] for r in paid],
        )

    # With net bids and budgets held fixed, demand can only fall as the
    # uniform fee rises. A revenue maximum occurs at a recorded threshold.
    thresholds = {0}
    for row in rows:
        if row["quote"]:
            thresholds.add(max(0, row["ceiling"] - min(row["quote"].values()) + 10000))
    best = max(thresholds, key=lambda t: (t * len(choices(rows, t)), -t))
    peak = best * len(choices(rows, best))
    return dict(
        pin=data["pin"],
        periods=len(rows),
        offers=sum(len(r["quote"]) for r in rows),
        observed=dict(
            paid=n,
            otherPurchases=n - len(solved),
            gas=observed["gas"],
            registryGas=registry,
            stewardGas=steward,
            officeGas=office,
            officeDeficit=office - observed["fees"],
            feeBreakEven=burden(office, n),
            registryBreakEven=burden(registry, n),
            stewardBreakEven=burden(steward, n),
            sponsoredCapital=subsidy,
            gasPlusFullGrantBreakEven=burden(office + subsidy, n),
            fixedVolumeXXRegistryMargin=n * 30000 - registry,
            fixedVolumeXXStewardMargin=n * 10000 - steward,
        ),
        matched=dict(
            directNoFee=scenario(0),
            closedXIX=scenario(10000, allow_outside=False),
            openXIX=scenario(10000),
            xxSellersAbsorb=scenario(40000, False),
            xxSameSellerNet=scenario(40000),
            xxLifetimeBudget=scenario(40000, budget=1000000),
        ),
        bestExPostUniformFee=best,
        peakFeeRevenue=peak,
        peakLessOfficeGas=peak - office,
    )


def study(folder):
    def read(name):
        raw = (folder / name).read_bytes()
        check(hashlib.sha256(raw).hexdigest() == INPUTS[name])
        return json.loads(raw)

    offers = read("competition.json")
    outcomes = read("outcomes.json")
    return {k: run(offers[k], outcomes[k]) for k in ("rc0", "rc1", "rc2")}


if __name__ == "__main__":
    print(json.dumps(study(Path(sys.argv[1])), indent=2))
