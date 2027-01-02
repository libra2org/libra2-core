"""The market for a customer that already left. Pure, integer, fixed in advance.

Every route's price and outcome is drawn before any choice, so each policy is scored on the
same opportunities. The live laboratory executes the adaptive path; replaying this file must
reproduce it exactly.

    python economy.py replay <plan.json> <seeds.json>
"""
import hashlib, json, sys

CUSTOMERS, ROUNDS, FEE, LIMIT, GROUP = 3, 4, 40_000, 1_000_000, 3_000_000
RELIABILITY = (5, 20, 35, 50)          # percent of work that fails, latent, one draw per provider and block
HISTORY = 6                            # outside jobs each customer observed since it left
# Gas a customer pays for each call, measured on development deployments and frozen in the plan.
GAS = dict(rejoin=1_700, grant=5_900, consent=49_900, order=15_200, close=1_800)
SUPPLIERS = ("forge", "mill")
POLICIES = ("loyal", "optimizer", "adaptive")


def draw(seed, *tag):
    return int.from_bytes(hashlib.sha256("/".join(map(str, (seed, *tag))).encode()).digest()[:8], "big")


def block(seed):
    """Everything the world knows. Participants see prices and their own past only."""
    cost = {s: 155_000 + draw(seed, "cost", s) % 66_000 for s in SUPPLIERS + ("outside",)}
    fail = {s: RELIABILITY[draw(seed, "fail", s) % 4] for s in SUPPLIERS + ("outside",)}
    bad = lambda s, *t: draw(seed, "outcome", s, *t) % 100 < fail[s]
    rows = []
    for t in range(CUSTOMERS * ROUNDS):
        v = draw(seed, "need", t); a = 30 + v % 26
        rows.append(dict(t=t, customer=t % CUSTOMERS, lot=1 + t // CUSTOMERS, a=a, b=20 + (v // 26) % (93 - a - 20), value=355_000 + v // 10_000_000 % 345_001,
                         local=295_000 + v // 1000 % 320_001, fails={s: bad(s, t) for s in cost}))
    past = [sum(bad("outside", "past", c, i) for i in range(HISTORY)) for c in range(CUSTOMERS)]
    first = [SUPPLIERS[draw(seed, "first", c) % 2] for c in range(CUSTOMERS)]
    return dict(cost=cost, fail=fail, rows=rows, past=past, first=first)


def ask(cost, sharp=False):
    """The historical tariff, or the return tariff of a supplier that lost everybody."""
    return cost + cost // (40 if sharp else 6) + FEE


def outside_price(cost):
    return cost + (cost + 9) // 10


def score(value, price, gas, misses, seen):
    """Expected net with a prior of four observations at the mean of RELIABILITY."""
    n = 40 + 10 * seen; f = 11 + 10 * misses
    return (n - f) * (value - price) // n - gas


def choose(policy, need, offers, seen):
    """offers: {route: (price, gas, affordable)}; seen: {route: (misses, jobs)} from this customer's own past."""
    if policy == "loyal":
        return "outside" if need["value"] > offers["outside"][0] else "none"
    best = [(0, "none"), (need["value"] - need["local"], "local")]
    for route, (price, gas, ok) in offers.items():
        if ok: best.append((score(need["value"], price, gas, *(seen.get(route, (0, 0)) if policy == "adaptive" else (0, 0))), route))
    return max(best)[1]


def play(seed, policy, gas=None):
    gas = gas or GAS; w = block(seed); asks = {s: ask(w["cost"][s]) for s in SUPPLIERS}; out = outside_price(w["cost"]["outside"])
    cs = [dict(joined=False, gross=asks[w["first"][c]], slots=1, grants=set(), seen={"outside": (w["past"][c], HISTORY), w["first"][c]: (0, 1)}, net=0) for c in range(CUSTOMERS)]
    sold = {s: 0 for s in SUPPLIERS}; repriced = []; rows = []; margin = {s: 0 for s in SUPPLIERS}; office = 0
    for n in w["rows"]:
        if n["t"] == CUSTOMERS * ROUNDS // 2:
            for s in SUPPLIERS:
                if not sold[s]:
                    asks[s] = ask(w["cost"][s], True); repriced.append(s)
                    for c in cs: c["grants"].discard(s)
        c = cs[n["customer"]]; group = sum(x["gross"] for x in cs)
        offers = {"outside": (out, 0, True)}
        for s in SUPPLIERS:
            g = (0 if c["joined"] else gas["rejoin"]) + (0 if s in c["grants"] else gas["grant"] + gas["consent"]) + gas["order"] + gas["close"]
            offers[s] = (asks[s], g, c["gross"] + asks[s] <= LIMIT and group + asks[s] <= GROUP and (s in c["grants"] or c["slots"] < 6))
        r = choose(policy, n, offers, c["seen"]); net = 0; failed = False
        if r == "local": net = n["value"] - n["local"]
        elif r != "none":
            price, g, _ = offers[r]; failed = n["fails"][r]; net = (0 if failed else n["value"] - price) - g
            m, k = c["seen"].get(r, (0, 0)); c["seen"][r] = (m + failed, k + 1)
        returned = r in SUPPLIERS and not c["joined"]
        if r in SUPPLIERS:
            if r not in c["grants"]: c["grants"].add(r); c["slots"] += 1
            c["joined"] = True; c["gross"] += asks[r]; sold[r] += 1
            if not failed: margin[r] += asks[r] - FEE - w["cost"][r]; office += FEE
        c["net"] += net
        rows.append(dict(t=n["t"], customer=n["customer"], route=r, price=offers[r][0] if r in offers else 0, failed=failed, net=net, returned=returned, sharp=r in repriced))
    return dict(policy=policy, net=sum(c["net"] for c in cs), rows=rows, returns=sum(r["returned"] for r in rows), orders=sum(sold.values()), repriced=repriced,
                winback=sum(r["sharp"] for r in rows), margin=margin, office=office, gross=[c["gross"] for c in cs])


def native_only(seed, gas=None):
    """Forced native comparator: always the cheapest affordable supplier, or nothing."""
    w = block(seed); gas = gas or GAS; asks = {s: ask(w["cost"][s]) for s in SUPPLIERS}; s = min(asks, key=asks.get); net = 0
    gross = [asks[w["first"][c]] for c in range(CUSTOMERS)]; known = [False] * CUSTOMERS
    for n in w["rows"]:
        c = n["customer"]
        if gross[c] + asks[s] > LIMIT or sum(gross) + asks[s] > GROUP: continue
        net += (0 if n["fails"][s] else n["value"] - asks[s]) - gas["order"] - gas["close"] - (0 if known[c] else gas["rejoin"] + gas["grant"] + gas["consent"])
        known[c] = True; gross[c] += asks[s]
    return net


def verdicts(results):
    each = lambda f: all(f(r) for r in results); N = CUSTOMERS * ROUNDS
    p = lambda ok: "PASS" if ok else "FAIL"
    return dict(
        returnDemand=p(each(lambda r: r["adaptive"]["returns"] >= 1)),
        doorValue=p(each(lambda r: r["adaptive"]["net"] > r["loyal"]["net"])),
        learning=p(each(lambda r: r["changed"] > 0 and r["adaptive"]["net"] > max(r["loyal"]["net"], r["optimizer"]["net"]))),
        nativeAdvantage=p(each(lambda r: (r["native"] - r["loyal"]["net"]) >= N * max(10_000, abs(r["loyal"]["net"]) // N // 20))),
        winback=p(any(r["adaptive"]["winback"] and any(r["adaptive"]["margin"][s] > 0 for s in r["adaptive"]["repriced"]) for r in results)))


def evaluate(seeds, gas=None):
    res = []
    for s in seeds:
        r = {p: play(s, p, gas) for p in POLICIES}; r["native"] = native_only(s, gas); r["world"] = {k: block(s)[k] for k in ("cost", "fail", "past", "first")}
        r["changed"] = sum(a["route"] != b["route"] for a, b in zip(r["adaptive"]["rows"], r["optimizer"]["rows"])); res.append(r)
    return dict(blocks=res, verdicts=verdicts(res))


if __name__ == "__main__":
    if sys.argv[1] == "sensitivity":
        # Development seeds only. What would have to change for coming back to be worth it? A simulation, not a result.
        rows = []
        for fee, markup in ((40_000, 6), (20_000, 6), (10_000, 6), (0, 6), (40_000, 10), (20_000, 10), (10_000, 10), (0, 10)):
            FEE = fee; old = ask; ask = lambda c, sharp=False, m=markup: c + c // (40 if sharp else m) + FEE
            rs = [evaluate(["dev-%d" % i])["blocks"][0] for i in range(1000)]; ask = old
            rows.append(dict(fee=fee, markupPercent=100 // markup, blocksWithReturn=sum(r["adaptive"]["returns"] > 0 for r in rs) / 1000, doorPositive=sum(r["adaptive"]["net"] > r["loyal"]["net"] for r in rs) / 1000, ordersPerBlock=sum(r["adaptive"]["orders"] for r in rs) / 1000))
        print(json.dumps(dict(blocks=1000, seeds="dev-0..dev-999", scope="simulation on development seeds", rows=rows), indent=1))
    else:
        plan = json.load(open(sys.argv[2])); seeds = json.load(open(sys.argv[3]))
        assert [hashlib.sha256(s.encode()).hexdigest() for s in seeds] == plan["commitments"], "seed commitment"
        print(json.dumps(evaluate(seeds, plan["gas"]), indent=1, sort_keys=True))
