"""The market blocks. Freeze the plan, then execute the adaptive customers' choices natively.

    python market_run25.py freeze <out dir>      plan.json with digests and seed commitments; seeds.json stays private
    python market_run25.py run <plan dir> <i>    one held-out block on its own deployment
    python market_run25.py dev <seed text>       a development block, never scored
"""
import hashlib, json, secrets, sys, time
from pathlib import Path
import economy
from lab25 import Doors, R, check, exchange, load, save, spec, HERE

CODE = ("economy.py", "market25.py", "market_run25.py", "outside25.py", "actor25.py", "lab25.py", "calc.py", "workshop/sources/return.move")
digests = lambda: {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in CODE}


class Block(Doors):
    customers = ("c0", "c1", "c2"); workers = 6; deposit = 1_000_000

    def __init__(self, seed, gas):
        self.key, self.gasplan = seed, gas; self.w = economy.block(seed); self.suppliers = {s: economy.ask(self.w["cost"][s]) for s in economy.SUPPLIERS}; super().__init__("market")

    def trial(self):
        w, a = self.w, self.a; out = self.d / "outside"; cost = w["cost"]["outside"]; quote = economy.outside_price(cost); n = 0; seen = []
        bad = {s: [] for s in economy.SUPPLIERS}
        for r in w["rows"]:
            for s in bad:
                if r["fails"][s]: bad[s].append(a["c%d" % r["customer"]] + ":" + str(r["lot"]))
        for s, f in bad.items(): save(self.dirs[s] / "faults.json", f)
        # A real purchase history, then every customer leaves and works outside.
        self.supplying(*economy.SUPPLIERS)
        for c in self.customers:
            s = w["first"][int(c[1])]; self.delegate(c, 0, s); self.buy(c, 0, s, 0); self.act(c, ("leave", a[c])); misses = 0
            for i in range(economy.HISTORY):
                fail = i < w["past"][int(c[1])]; x = exchange(out / f"past-{c}-{i}", spec(n), cost, fail, bool(n % 2)); n += 1; misses += x["outcome"] != "accepted"
            seen.append({"outside": [misses, economy.HISTORY], s: [0, 1]})
        self.serve("registry", "steward"); rows = []; sold = dict.fromkeys(economy.SUPPLIERS, 0); repriced = []
        for r in w["rows"]:
            if r["t"] == economy.CUSTOMERS * economy.ROUNDS // 2:
                lost = [s for s in economy.SUPPLIERS if not sold[s]]; self.stop("registry", "steward", *lost)
                for s in lost:
                    new = economy.ask(w["cost"][s], True); self.act(s, ("leave", a[s])); self.reopen(s, 0, new, 120_000); self.suppliers = dict(self.suppliers, **{s: new}); repriced.append(s)
                self.serve("registry", "steward"); self.supplying(*lost)
            i = r["customer"]; c = "c%d" % i; need = {k: r[k] for k in ("lot", "a", "b", "value", "local")}; was = self.who(c)["retired"]
            save(self.dirs[c] / "in.json", dict(need=need, outside=quote, seen=seen[i], gas=self.gasplan)); self.start_firm(c, "market"); self.wait_firm(c, 300); d = load(self.dirs[c] / "out.json"); route = d["route"]; failed = False; net = 0
            if route == "outside": x = exchange(out / f"t{r['t']}", spec(r["t"]), cost, r["fails"]["outside"], bool(r["t"] % 2)); failed = x["outcome"] != "accepted"; net = r["value"] - x["debit"] if not failed else 0
            elif route == "local": net = r["value"] - r["local"]
            elif route != "none": failed = d["failed"]; sold[route] += 1; net = (0 if failed else r["value"] - d["offers"][route][0]) - d["offers"][route][1]
            if route in ("outside", *economy.SUPPLIERS): m, k = seen[i].get(route, (0, 0)); seen[i][route] = [m + failed, k + 1]
            rows.append(dict(t=r["t"], customer=i, route=route, price=d["offers"][route][0] if route in d["offers"] else 0, failed=failed, net=net, returned=was and not self.who(c)["retired"], sharp=route in repriced, measuredGas=d["gas"])); print("opportunity", rows[-1], flush=True)
        self.stop("registry", "steward", *economy.SUPPLIERS); plan = economy.play(self.key, "adaptive", self.gasplan)
        same = [{k: v for k, v in r.items() if k != "measuredGas"} for r in rows] == plan["rows"]; m = self.m()
        self.facts = dict(seed=self.key, rows=rows, equalsPlan=same, repriced=repriced, planRepriced=plan["repriced"], plannedNet=plan["net"], net=sum(r["net"] for r in rows), fees=m["fees"], outsideJobs=n + sum(r["route"] == "outside" for r in rows))
        save(self.out / "market.json", self.facts); check(same and repriced == plan["repriced"], ("executed path differs from the plan", rows, plan["rows"]))


def freeze(d):
    d = Path(d); d.mkdir(); seeds = [secrets.token_hex(32) for _ in range(3)]; gas = economy.GAS
    plan = dict(profile="genesis-xxv-market/1", frozen=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), code=digests(), commitments=[hashlib.sha256(s.encode()).hexdigest() for s in seeds], gas=gas,
                customers=economy.CUSTOMERS, rounds=economy.ROUNDS, fee=economy.FEE, limit=economy.LIMIT, group=economy.GROUP, reliability=economy.RELIABILITY, history=economy.HISTORY, policies=economy.POLICIES,
                scoring="expected net under a Beta prior of four observations at the mean failure rate; ties and losses fail; no replacement draws")
    save(d / "plan.json", plan); save(d / "seeds.json", seeds); print(json.dumps(plan, indent=1))


if __name__ == "__main__":
    import signal; signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    if sys.argv[1] == "freeze": freeze(sys.argv[2])
    else:
        if sys.argv[1] == "dev": seed, gas, label = sys.argv[2], economy.GAS, "dev"
        else:
            d = Path(sys.argv[2]); plan = load(d / "plan.json"); i = int(sys.argv[3]); seed = load(d / "seeds.json")[i]; gas = plan["gas"]; label = str(i)
            check(plan["code"] == digests(), "code changed after the freeze"); check(hashlib.sha256(seed.encode()).hexdigest() == plan["commitments"][i])
        with (R / "started").open("x") as f: print(hashlib.sha256(seed.encode()).hexdigest(), label, file=f)
        Block(seed, gas).run()
