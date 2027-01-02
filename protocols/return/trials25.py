"""The declared trials. ``python trials25.py <name> [python|node]``. Expected outcomes are in the code, before the run."""
import json, os, secrets, sys, threading, time
from lab25 import Doors, R, check, exchange, free_port, load, save, serial, short, spec, HERE, normalize, ZERO
import calc
sys.path.insert(0, str(HERE.parent / "exit"))
import safe


class Oneway(Doors):
    """The v0.24.0 charter. A customer that left can never come back as itself."""
    charter = "exit"; extra = ("alias",); deposit = 500_000

    def trial(self):
        self.supplying("mill"); self.delegate("acme", 0, "mill"); self.buy("acme", 0, "mill", 0); before = self.who("acme"); self.act("acme", ("leave", self.a["acme"]))
        x = self.act("registry", ("permit", self.a["acme"], dict(expect="AUTH", why="the address is already a person, retired or not")))[0]
        self.act("steward", ("permit", self.a["acme"], dict(expect="STATE", why="its approval is still set")))
        self.act("acme", ("join", secrets.token_hex(32), 0, 1, 0, 0, dict(expect="AUTH", why="it is still joined")))
        # The way around: the same customer under a new name.
        self.act("registry", ("permit", self.a["alias"])); self.act("steward", ("permit", self.a["alias"])); self.act("alias", ("join", secrets.token_hex(32), 500_000, 1, 0, 0))
        m = self.m(); old, new = self.who("acme", m), self.who("alias", m)
        self.facts = dict(refused=x, before=before["gross"], retiredGross=old["gross"], aliasGross=new["gross"], remainingAsItself=1_000_000 - old["gross"], remainingAsAlias=1_000_000 - new["gross"],
                          regained=old["gross"], seatsLeft=12 - len(m["people"]), groupLeft=3_000_000 - sum(p["gross"] for p in m["people"]),
                          bound="each new name is worth min(1,000,000, what is left of the 3,000,000 common mandate); at most 12 names; each needs both offices")


class Returning(Doors):
    """First experiment: buy, lose the client, leave, buy outside, return, buy again, then the late signature arrives."""
    customers = ("acme", "bolt"); workers = 3; deposit = 500_000; language = "python"

    def trial(self):
        self.supplying("forge", "mill"); self.delegate("acme", 0, "mill"); self.buy("acme", 0, "mill", 0)
        # The original client signs one more order. The bytes are held, the client is destroyed.
        late = self.many({"acme": [("order", *self.terms("acme", 0, "mill", 1, 200_000), dict(key="acme-0"))]}, "hold")["acme"][0]; save(self.out / "withheld.json", late)
        before = self.who("acme"); self.act("acme", ("leave", self.a["acme"]), ("withdraw", self.a["acme"], before["credit"]))
        out = exchange(self.d / "outside-job", spec(7), 210_000, reverse=self.language == "node"); check(out["outcome"] == "accepted"); gone = self.who("acme")
        self.serve("registry", "steward", "acme")
        # The outside quote is set high so that this trial exercises the door. Demand is measured only in the market blocks.
        need = dict(lot=2, a=33, b=41, value=620_000, outside=dict(price=440_000, seen=[2, 6]))
        d = self.m(); newest = None
        r = self.client("replacement", "acme", self.language, need); check(r["result"]["outcome"] == "used"); a, b = r["result"]["before"], r["result"]["after"]
        check(a["gross"] == before["gross"] == gone["gross"] and b["gross"] == a["gross"] + 200_000 and b["generation"] == a["generation"] == 1 and b["successor"] == a["successor"], "identity carried")
        check(b["slotsLeft"] == a["slotsLeft"] - 1 and b["lotsHeld"] == sorted(a["lotsHeld"] + [2]) and b["open"] == 0, "consumption carried"); self.stop("acme")
        x = self.release(late, "AUTH", "the return revoked every older grant")
        self.facts = dict(language=self.language, before=before, gone=gone, client=r, outside=out, withheld=x, after=self.who("acme"))
        # M08. The same question through a gateway that hides the newest charter transaction.
        self.stop("registry", "steward"); self.delegate("bolt", 0, "forge"); j, o = self.book("bolt", 0, "forge", 0); hidden = self.use("bolt", j)
        need2 = dict(lot=1, a=30, b=40, value=620_000, outside=dict(price=440_000, seen=[2, 6])); self.act("bolt", ("leave", self.a["bolt"]))
        newest = max((h for h in self.charter_rows()), key=lambda r: r[0]); self.serve("registry", "steward", "bolt")
        self.level()  # a seat that lags is not a seat that lies; the trial is about the second
        with self.liar(newest[1]) as (url, seen):
            old = self.fooled(url); r2 = self.client("lied-to", "bolt", "node" if self.language == "python" else "python", need2, url=url)
        check(old["version"] < newest[0] and newest[0] in r2["scope"]["omitted"] and r2["result"]["outcome"] == "used", ("omission", old, newest, r2["scope"]))
        self.facts["omission"] = dict(hidden=newest, requestsFiltered=sum(seen), oldMethod=old, newMethod=r2["scope"], client=r2["language"], outcome=r2["result"]["outcome"])

    def charter_rows(self):
        end = self.version(); rows = []
        for s in range(0, end + 1, 100):
            rows += [(int(x["version"]), short(x["hash"])) for x in self.read(0, f"/transactions?start={s}&limit=100") if x["type"] == "user_transaction" and x["success"] and "::lot::" in x.get("payload", {}).get("function", "")]
        return rows

    def fooled(self, url):
        """XXIV's own discovery against the same gateway: a genuine, stale Market."""
        d = self.d / "old-reader"; self.pins(d); (d / "proofs").mkdir(); cwd = os.getcwd()
        import importlib.util
        os.chdir(d)
        try:
            s = importlib.util.spec_from_file_location("client24", HERE.parent / "exit/client.py"); c24 = importlib.util.module_from_spec(s); s.loader.exec_module(c24)
            x = c24.discover(dict(url=url, pin=self.pin, waypoint=self.waypoint, minimum=0, introduced=0, principal=self.a["bolt"], addresses=self.a))
        finally: os.chdir(cwd)
        return dict(version=x["version"], believesRetired=next(p for p in x["market"]["people"] if p["id"] == self.a["bolt"])["retired"])


class Naive(Returning):
    """The matched control: the same start, the same held bytes, and a charter without the no-resurrection block.

    A client would reuse the old grant that this charter leaves alive, and so spend the sequence number of the held order.
    The return is therefore made step by step with a new worker, which leaves the held order untouched."""
    charter = "naive"

    def trial(self):
        self.supplying("forge", "mill"); self.delegate("acme", 0, "mill"); self.buy("acme", 0, "mill", 0)
        late = self.many({"acme": [("order", *self.terms("acme", 0, "mill", 1, 200_000), dict(key="acme-0"))]}, "hold")["acme"][0]; save(self.out / "withheld.json", late)
        before = self.who("acme"); self.act("acme", ("leave", self.a["acme"]), ("withdraw", self.a["acme"], before["credit"])); gone = self.who("acme")
        self.reopen("acme", 400_000, 0, 0); self.delegate("acme", 1, "mill"); self.buy("acme", 1, "mill", 2); back = self.who("acme"); check(back["gross"] == before["gross"] + 200_000)
        x = self.release(late, "OK", "no-resurrection removed: the old grant lives again"); after = self.who("acme"); check(after["gross"] == back["gross"] + 200_000, "the forgotten order took the money")
        self.facts = dict(language="stepwise", before=before, gone=gone, returned=back, withheld=x, after=after)


class Dormant(Doors):
    """A right that looked dead to v0.24.0 comes back. Live boundary, real signatures, both calculators."""
    nominees = dict(forge="heir"); deposit = 400_000; workers = 3

    def trial(self):
        a = self.a; self.delegate("acme", 0, "forge"); late = self.many({"acme": [("order", *self.terms("acme", 0, "forge", 0, 300_000), dict(key="acme-0"))]}, "hold")["acme"][0]
        self.act("heir", ("rotate", a["forge"]), ("rotate", a["forge"])); m, now = self.m(), self.now(); check(self.who("forge", m)["recovering"])
        pol = dict(principal=a["acme"], pin=self.pin, workers={a["acme-0"]: dict(maxExposure=300_000, lots=[0])}); prop = dict(price=200_000, ceiling=0, lot=1, supplier=a["mill"], preferred=ZERO)
        old, new = safe.decide(m, a["acme"], prop, now, "exit", pol), calc.decide(m, a["acme"], prop, now, "return", pol); check(old["allow"] and not new["allow"], (old["reason"], new["reason"]))
        save(self.out / "boundary.json", dict(market=m, time=now, policy=pol, proposal=prop))
        self.delegate("acme", 1, "mill"); self.act("steward", ("rotate", a["forge"])); x = self.release(late, "OK", "ratification revived the supplier, and the old order with it")
        _, y = self.book("acme", 1, "mill", 1, "MONEY", "v0.24.0 called this purchase safe")
        job = self.terms("acme", 0, "forge", 0, 300_000)[0]; self.until(lambda: self.now() > self.m()["jobs"][0]["expires"] + 1, 90); self.act("acme", ("refund", job)); self.book("acme", 1, "mill", 1)
        self.supplying("mill"); self.use("acme", self.terms("acme", 1, "mill", 1, 200_000)[0])
        # Succession and return together. The old controller is a stranger now.
        self.act("heir", ("leave", a["forge"])); self.act("registry", ("permit", a["forge"])); self.act("steward", ("permit", a["forge"]))
        self.act("forge", ("rejoin", a["forge"], 0, 300_000, 120_000, dict(expect="AUTH", why="stale controller"))); self.act("heir", ("rejoin", a["forge"], 0, 300_000, 120_000))
        self.act("heir", ("rotate", a["forge"], dict(expect="STATE", why="the one succession is already used")))
        self.book("acme", 0, "forge", 2, "AUTH", "the supplier returned, so the old grant is dead"); self.facts = dict(v24=dict(allow=old["allow"], reason=old["reason"]), v25=dict(allow=new["allow"], reason=new["reason"]), revived=x, purchase=y, supplier=self.who("forge"))


class Hostile(Doors):
    """Everything that must not work, and the withdrawals that must."""
    customers = ("acme", "bolt"); workers = 3; deposit = 700_000; extra = ("alias",)

    def trial(self):
        a = self.a; A = a["acme"]; F = a["forge"]; no = lambda e, why, **k: dict(expect=e, why=why, **k)
        self.supplying("mill"); self.start_firm("forge", "supply"); self.delegate("bolt", 0, "forge"); self.buy("bolt", 0, "forge", 0); self.stop("forge")
        # M05. The supplier leaves and returns. A customer that never left keeps no power it thought was dead.
        self.act("forge", ("leave", F)); self.book("bolt", 0, "forge", 1, "AUTH", "supplier is gone"); self.reopen("forge", 0, 150_000, 120_000)
        self.suppliers = dict(self.suppliers, forge=150_000); self.book("bolt", 0, "forge", 1, "AUTH", "grant predates the supplier's return"); self.start_firm("forge", "supply"); self.delegate("bolt", 1, "forge"); self.buy("bolt", 1, "forge", 1)
        supplier = self.who("forge")
        # M06. Every unauthorized or incomplete return, with a withdrawal at each stage of the door.
        self.delegate("acme", 0, "mill"); self.buy("acme", 0, "mill", 0); before = self.who("acme"); self.act("registry", ("permit", A, no("AUTH", "an active principal has no door to reopen")))
        self.act("acme", ("leave", A), ("withdraw", A, 1000), ("rejoin", A, 0, 0, 0, no("STATE", "no consent"))); self.act("steward", ("permit", A, no("STATE", "the registrar goes first")))
        self.act("registry", ("permit", A), ("permit", A, no("AUTH", "already open")))
        self.act("acme", ("withdraw", A, 1000), ("rejoin", A, 0, 0, 0, no("STATE", "one consent")), ("join", secrets.token_hex(32), 0, 1, 0, 0, no("AUTH", "one consent, wrong door")), ("rejoin", A, 0, 0, 0, no("AUTH", "a worker is not the principal", key="acme-0")))
        self.act("steward", ("permit", A), ("permit", A, no("STATE", "consent is given once")), ("rejoin", A, 0, 0, 0, no("AUTH", "an office cannot return for the principal")))
        self.act("registry", ("rejoin", A, 0, 0, 0, no("AUTH", "an office cannot return for the principal"))); self.act("bolt", ("rejoin", A, 0, 0, 0, no("AUTH", "a stranger")))
        self.act("acme", ("rejoin", A, 0, 0, 0, no("AUTH", "a worker with both consents present", key="acme-0")), ("join", secrets.token_hex(32), 0, 1, 0, 0, no("AUTH", "a second first admission would reset credit, role and successor")),
                 ("grant", A, a["acme-1"], a["mill"], 200_000, self.now() + 600, no("AUTH", "no delegation before the return")), ("rejoin", A, 0, 200_000, 0, no("DATA", "a customer posts no ask")), ("withdraw", A, 1000))
        mid = self.who("acme"); self.act("acme", ("rejoin", A, 50_000, 0, 0), ("rejoin", A, 0, 0, 0, no("STATE", "twice"))); after = self.who("acme")
        check(after["credit"] == mid["credit"] + 50_000 and all(after[k] == before[k] for k in ("gross", "generation", "successor", "controller", "role", "open")), "return changed something it must carry")
        self.book("acme", 0, "mill", 1, "AUTH", "grant predates the return"); self.delegate("acme", 1, "mill"); self.book("acme", 1, "mill", 0, "STATE", "lot 0 stays consumed"); self.buy("acme", 1, "mill", 1)
        # M13. A new name on the new charter: the same fresh authority, the same native bound.
        self.act("registry", ("permit", a["alias"])); self.act("steward", ("permit", a["alias"])); self.act("alias", ("join", secrets.token_hex(32), 100_000, 1, 0, 0)); m = self.m()
        self.facts = dict(before=before, after=after, supplier=supplier, alias=dict(gross=self.who("alias", m)["gross"], regained=self.who("acme", m)["gross"], groupLeft=3_000_000 - sum(p["gross"] for p in m["people"]), seatsLeft=12 - len(m["people"])), withdrawals=3)


class Cuts(Doors):
    """The client is killed with each request in flight. Another implementation finishes from the ledger alone."""
    customers = ("a0", "a1", "a2", "a3", "a4", "a5"); workers = 2; deposit = 400_000; suppliers = dict(forge=200_000, mill=200_000)
    stages = ("registry", "steward", "rejoin", "grant", "consent", "order")

    def trial(self):
        self.supplying("forge", "mill"); shop = lambda i: ("forge", "mill")[i % 2]; rows = []
        for i, c in enumerate(self.customers): self.delegate(c, 0, shop(i)); self.buy(c, 0, shop(i), 0); self.act(c, ("leave", self.a[c]))
        self.serve("registry", "steward", *self.customers); need = dict(lot=1, a=31, b=42, value=620_000, outside=dict(price=440_000, seen=[2, 6]))
        for i, (c, cut) in enumerate(zip(self.customers, self.stages)):
            pair = ("python", "node") if i % 2 == 0 else ("node", "python"); before = self.who(c); x = self.client(f"{c}-first", c, pair[0], need, cut=cut); check(x["exit"] == -9 or x["exit"] == 137, x["exit"]); y = self.client(f"{c}-second", c, pair[1], need)
            check(y["result"]["outcome"] == "used"); m = self.m(); me = self.who(c, m); jobs = [j for j in m["jobs"] if j["owner"] == self.a[c] and j["lot"] == 1]; check(len(jobs) == 1 and me["gross"] == before["gross"] + 200_000 and me["credit"] == max(before["credit"], 200_000) - 200_000, "one deposit, one order")
            log = [json.loads(s) for s in (self.dirs[c] / "actor.ndjson").read_text().splitlines()]; n = {op: sum(r["event"] == "tx" and r["op"] == op and r["success"] for r in log) for op in ("rejoin", "order")}; check(n == dict(rejoin=1, order=2), n)
            rows.append(dict(customer=c, cut=cut, first=x["language"], second=y["language"], did=y["result"]["did"], seconds=y["seconds"], returns=1, orders=1))
        self.facts = dict(rows=rows)


class Race(Doors):
    """Lifetime, shared and exclusive limits under a return and two simultaneous signatures."""
    customers = ("c0", "c1", "c2", "c3", "c4"); workers = 3; deposit = 1_000_000; suppliers = dict(forge=450_000, mill=200_000)

    def trial(self):
        a = self.a; self.supplying("forge", "mill")
        for c in self.customers[:3]: self.delegate(c, 0, "forge"); self.buy(c, 0, "forge", 0); self.buy(c, 0, "forge", 1)
        # c0 has used 900,000 of its 1,000,000. Leaving and returning must not refill it.
        self.act("c0", ("leave", a["c0"])); self.reopen("c0", 300_000, 0, 0); self.delegate("c0", 1, "mill"); _, cap = self.book("c0", 1, "mill", 2, "CAP", "the lifetime limit survived the return")
        # The withheld pair: both lawful alone, the common mandate has room for one. Both racers have been away.
        for c in ("c3", "c4"): self.act(c, ("leave", a[c])); self.reopen(c, 0, 0, 0); self.delegate(c, 0, "mill")
        gross = sum(p["gross"] for p in self.m()["people"]); check(gross == 2_700_000)
        held = {c: r[0] for c, r in self.many({c: [("order", *self.terms(c, 0, "mill", 0, 200_000), dict(key=c + "-0"))] for c in ("c3", "c4")}, "hold").items()}; gate = threading.Barrier(2); got = {}
        self.note(event="expect", n=0, by="c3-0 and c4-0", op="simultaneous orders", outcome="exactly one OK and one GROUP_CAP", why="300,000 left, two orders of 200,000")
        def shoot(c, seat): gate.wait(); self.post(held[c]["blob"], seat); got[c] = None
        ts = [threading.Thread(target=shoot, args=(c, i)) for i, c in enumerate(held)]; [t.start() for t in ts]; [t.join() for t in ts]
        for c in held: got[c] = self.outcome(held[c]["hash"]); self.note(event="got", n=0, by=c, **got[c])
        check(sorted(x["outcome"] for x in got.values()) == ["GROUP_CAP", "OK"], got); win = next(c for c in got if got[c]["outcome"] == "OK"); self.use(win, self.terms(win, 0, "mill", 0, 200_000)[0]); m = self.m()
        self.facts = dict(overLifetime=cap, race=got, groupGross=sum(p["gross"] for p in m["people"]), gross={c: self.who(c, m)["gross"] for c in self.customers})


class Secondhour(Doors):
    """Every offer dies at 3,600 seconds. The market goes on."""
    customers = ("acme", "bolt"); workers = 3; deposit = 900_000

    def trial(self):
        a = self.a; self.supplying("forge"); start = self.now(); mill = self.who("mill")["expiry"]; self.delegate("acme", 0, "forge"); self.buy("acme", 0, "forge", 0)
        self.until(lambda: self.now() > mill - 3470, 200); self.delegate("bolt", 0, "mill", until=self.now() + 3560); edge = next(g["until"] for g in self.m()["grants"] if g["agent"] == a["bolt-0"]); check(edge > mill + 30, (edge, mill))
        self.until(lambda: self.now() > mill + 2, 4000); _, x = self.book("bolt", 0, "mill", 0, "AUTH", "the supplier's offer has expired, the grant has not"); self.until(lambda: self.now() > edge + 2, 400); _, y = self.book("bolt", 0, "mill", 0, "TIME", "the grant has expired too")
        self.act("mill", ("leave", a["mill"])); self.reopen("mill", 0, 200_000, 120_000); self.stop("forge"); self.act("forge", ("leave", a["forge"])); self.reopen("forge", 0, 300_000, 120_000); self.supplying("forge", "mill")
        self.act("acme", ("leave", a["acme"])); self.reopen("acme", 0, 0, 0); first = self.now() - start; check(first > 3600)
        self.delegate("acme", 1, "mill"); self.buy("acme", 1, "mill", 1); self.delegate("bolt", 1, "forge"); self.buy("bolt", 1, "forge", 1); m = self.m(); check(sum(j["state"] == 4 for j in m["jobs"]) == 3)
        self.facts = dict(offerExpired=x, grantExpired=y, openedAt=start, resumedAfter=first, finishedAfter=self.now() - start, used=3, gross={c: self.who(c, m)["gross"] for c in self.customers})


TRIALS = dict(oneway=Oneway, returning=Returning, naive=Naive, dormant=Dormant, hostile=Hostile, cuts=Cuts, race=Race, secondhour=Secondhour)

if __name__ == "__main__":
    import signal; signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    t = TRIALS[sys.argv[1]](sys.argv[1])
    if len(sys.argv) > 2: check(sys.argv[2] in ("python", "node")); t.language = sys.argv[2]
    with (R / "started").open("x") as f: print(*sys.argv[1:], file=f)
    t.run()
