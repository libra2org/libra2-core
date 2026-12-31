"""Post-study, same-quote comparisons. Integer laboratory octas, never a live order."""

from collections import Counter
import json
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from policy import (
    check,
    shortlist,
    LIMIT,
    CLIENTS,
    FIRMS,
    ROUTES,
    PRIMES,
    SHOPS,
    tariff,
)
from study import get
from audit21 import runpath


class Escrow:
    """A small control for the signed-order replay. No network or ABFT assumptions."""

    def __init__(self):
        self.available = {n: LIMIT for n in CLIENTS}
        self.pending = {}
        self.done = {}

    def accept(self, key, buyer, cost):
        value = buyer, cost
        if key in self.done or key in self.pending:
            check(self.done.get(key, self.pending.get(key)) == value)
            return False
        check(0 < cost <= self.available[buyer])
        self.available[buyer] -= cost
        self.pending[key] = value
        return True

    def release(self, key):
        if key in self.done:
            return False
        self.done[key] = self.pending.pop(key)
        return True


def controls(orders):
    # Fresh ephemeral test signers only. No privileged replay or live credentials.
    keys = {n: Ed25519PrivateKey.generate() for n in CLIENTS + PRIMES}
    replicas = [Escrow() for _ in range(3)]
    log = []
    for index, (buyer, lot, a, b, seller, cost) in enumerate(orders):
        blob = json.dumps(
            ["industry/control/1", buyer, lot, a, b, seller, cost],
            separators=(",", ":"),
        ).encode()
        signatures = [
            (keys[n].public_key(), keys[n].sign(blob)) for n in (buyer, seller)
        ]
        for pub, sig in signatures:
            pub.verify(sig, blob)
        log.append((blob, signatures))
        # One replica offline for each commit. Catch up from both signatures in order.
        for replica in [replicas[(index + j) % 3] for j in range(3)]:
            for pub, sig in signatures:
                pub.verify(sig, blob)
            k = buyer, lot
            check(replica.accept(k, buyer, cost))
            check(not replica.accept(k, buyer, cost))
            check(replica.release(k) and not replica.release(k))
    check(all(r.done == replicas[0].done and not r.pending for r in replicas))
    return dict(
        signedBilateral=len(log),
        twoOfThreeWithCatchup=len(replicas[0].done),
        replicaRetryRejections=6 * len(log),
    )


def evaluate(d, report=None):
    root = runpath(d)
    c = get(root / "anchor.json")
    a = c["addresses"]
    names = {v: k for k, v in a.items()}
    if report is None:
        report = get(
            d / ("corrected.json" if (d / "corrected.json").exists() else "audit.json")
        )
    from turnover import SCENARIOS, NOMINEES

    extended = c["kind"] in SCENARIOS
    check(c["pin"] == report["pin"])
    prices = report["offers"]
    paid = [j for j in report["jobs"] if j["state"] == 4]
    sales = Counter()
    spending = Counter()
    modeled = Counter()
    costs = {}
    for n in FIRMS:
        if a[n] not in prices:
            continue
        lines = [
            json.loads(s)
            for s in (root / (n + "-business.ndjson")).read_text().splitlines()
        ]
        (offer,) = [r for r in lines if r["event"] == "offer"]
        check(prices[a[n]] == tariff(offer["role"], offer["cost"]))
        costs[n] = offer["cost"]
    for j in paid:
        n = names[j["supplier"]]
        sales[n] += j["price"] - 40000
        spending[names[j["root"]]] += j["price"]
        # Observed private cost is a tariff parameter. Assembly has no separate observed cost.
        if j["stage"] != 3:
            modeled[n] += costs[n]
    firms = {}
    for p in report["people"]:
        n = names[p["id"]]
        gas = sum(
            report["roles"][k]["gas"] for k in [n] + [n + "-" + s for s in ROUTES[n]]
        )
        if extended and n in NOMINEES:
            backup = NOMINEES[n]
            gas += sum(
                row["gas"]
                for key, row in report["roles"].items()
                if key == backup or key.startswith(backup + "-")
            )
        check(p["credit"] == (LIMIT if n in CLIENTS else 0) + sales[n] - spending[n])
        firms[n] = dict(
            netSales=sales[n],
            purchases=spending[n],
            gasIncludingWorkers=gas,
            privateCostProxy=modeled[n],
            credit=p["credit"],
            grossLeft=LIMIT - p["gross"],
            spendable=min(LIMIT - p["gross"], p["credit"]),
            marginBeforeUnknownCosts=sales[n] - spending[n] - gas - modeled[n],
        )
    used = {(names[p["owner"]], p["lot"]): p for p in report["products"]}
    check(len(used) == len(report["products"]))
    totals = Counter()
    orders = []
    # Fixed minimum qualified ask on exactly the observed book and authority.
    # Central benchmark optimizes each intake under current budget, no future lookahead.
    remaining = {n: LIMIT for n in CLIENTS}
    central = {n: LIMIT for n in CLIENTS}
    centralOrders = Counter()
    for r in sorted(report["choices"], key=lambda x: (x["need"]["lot"], x["customer"])):
        n = r["customer"]
        g = r["need"]
        value, local, lot = g["value"], g["local"], g["lot"]
        outside = max(0, value - local)
        totals["localOnlyProxy"] += outside
        quotes = {a[k]: sum(prices[a[k]]) for k in PRIMES}
        check(quotes == r["quotes"] and r["ceiling"] == min(value, local) - 20000)
        fixed = shortlist(quotes, r["ceiling"], r["limit"], {})
        totals["adaptiveChanges"] += int(fixed != r["choice"])
        candidate = shortlist(quotes, r["ceiling"], remaining[n], {})
        if candidate:
            amount = quotes[candidate]
            remaining[n] -= amount
            orders.append((n, lot, g["a"], g["b"], names[candidate], amount))
            totals["directBuyerProxy"] += value - amount
        else:
            totals["directBuyerProxy"] += outside
        best = shortlist(quotes, min(value, local) - 1, central[n], {})
        if best:
            centralOrders[n] += 1
            central[n] -= quotes[best]
            totals["schedulerBuyerProxy"] += value - quotes[best]
        else:
            totals["schedulerBuyerProxy"] += outside
        if r["choice"] is None:
            totals["localDecisions" if outside else "abstentions"] += 1
            totals["buyerProxyBeforePurchases"] += outside
        else:
            totals["accepted"] += 1
            check(quotes[r["choice"]] <= min(r["limit"], r["ceiling"]))
            if (n, lot) in used:
                totals["buyerProxyBeforePurchases"] += value
            else:
                totals["incomplete"] += 1
    totals["replicatedBuyerProxy"] = totals["directBuyerProxy"]
    totals["centralOrders"] = sum(centralOrders.values())
    totals["nativeBuyerBeforeGas"] = totals.pop("buyerProxyBeforePurchases") - sum(
        spending[n] for n in CLIENTS
    )
    totals["nativeBuyerAfterBuyerGas"] = totals["nativeBuyerBeforeGas"] - sum(
        firms[n]["gasIncludingWorkers"] for n in CLIENTS
    )
    totals["nativeBuyerLessAllGas"] = totals["nativeBuyerBeforeGas"] - report["gas"]
    shops = Counter(names[j["supplier"]] for j in paid if j["stage"] == 2)
    buyers = Counter(n for n, _ in used)
    offices = {}
    for n in ("registry", "steward", "keeper", "publisher", "seed") + (
        () if extended else ("heir",)
    ):
        row = report["roles"][n]
        rate = {"registry": 30000, "steward": 10000}.get(n, 0)
        offices[n] = dict(
            gas=row["gas"],
            revenue=len(paid) * rate,
            gasMargin=rate * len(paid) - row["gas"],
            tradesAtObservedGas=(row["gas"] + rate - 1) // rate if rate else None,
        )
    if extended:
        check(
            sum(v["gas"] for v in offices.values())
            + sum(f["gasIncludingWorkers"] for f in firms.values())
            == report["gas"]
        )
    # A bad delivered cut also spent material even if the claim was refunded.
    bars = sum(j["stage"] == 1 and j["review"] != 0 for j in report["jobs"])
    return dict(
        series=c["kind"],
        customers=dict(buyers),
        returns=sum(v > 1 for v in buyers.values()),
        choices=len(report["choices"]),
        products=len(used),
        verifiedSales=len(report["proceeds"]),
        paid=len(paid),
        refunds=report["refunds"],
        useful=sum(p["useful"] for p in used.values()),
        barInput=100 * bars,
        shopSales=dict(shops),
        shopHHI=(
            sum(n * n for n in shops.values()) / sum(shops.values()) ** 2
            if shops
            else None
        ),
        commonControlHHI=1 if shops else None,
        gas=report["gas"],
        fee=report["operatorFees"],
        peakEscrow=report["peak"],
        sponsorFloat=80000000 * (len(a) - 1),
        offices=offices,
        firms=firms,
        projections=dict(totals),
        controls=controls(orders),
        gate="INCONCLUSIVE",
        limits="Post-study customer projections. Signed and replicated controls assume fulfillment, ignore supplier limits and use no network. Local output is modeled. No measured alternatives, operator labor, hardware, assembly costs or equivalent fault trials.",
    )
