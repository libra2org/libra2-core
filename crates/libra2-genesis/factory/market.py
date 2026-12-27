"""Bounded participant. No reference traces, private evaluator or system command interface."""

from wire import *
from sheet import shelf, solve, family, lower
import math, random, resource

SERVICE = "sheet.layout.v1"


def cpu():
    return time.process_time_ns()


def clock():
    return time.monotonic_ns()


def key(i):
    return f"ad-{i}"


def empty():
    return dict(n=0, hits=0, saved=0, ms=0.0, paid=0, late=0, verification=0.0)


def estimate(s):
    n = s["n"]
    return dict(
        success=(2 + s["hits"]) / (n + 3),
        sheets=(1 + s["saved"]) / (n + 1),
        uncertainty=1 / math.sqrt(n + 1),
        delay_ms=(300 + s["ms"]) / (n + 1),
        verify_ms=(0.1 + s["verification"]) / (n + 1),
    )


def choose(offers, stats, limit, base, learning):
    bids = []
    for q, sig in offers:
        i = q[4]
        s = estimate(stats.get(str(i), empty()) if learning else empty())
        price = q[9]
        gain = (base - q[8]) * 8
        value = (
            (gain - price) * s["success"]
            - 0.0005 * s["delay_ms"]
            - 0.05 * s["verify_ms"]
            + 0.1 * s["uncertainty"]
        )
        if price <= limit and value > 0:
            bids.append((-value, digest("tie", q), q))
    return min(bids) if bids else None


def route(task, base, arm, stats, seed):
    if not base:
        return "infeasible"
    if arm == "local" or base == lower(task):
        return "local"
    if arm == "direct":
        return "direct"
    if arm == "learning":
        s = estimate(stats)
        if (
            stats["n"] >= 2
            and (s["sheets"] * 8 - 3 - 0.001 * s["delay_ms"] < 0)
            and random.Random(seed).random() > 0.12
        ):
            return "local"
    return "solicit"


class Agent(Wallet):
    def __init__(self, d):
        super().__init__(d)
        self.statefile = self.d / "ledger.json"
        self.state = (
            read(self.statefile)
            if self.statefile.exists()
            else dict(
                stock=2400,
                plans={},
                results={},
                learn={},
                suppliers={},
                cost={},
                capacity={},
                seen={},
            )
        )
        self.arm = self.conf["arm"]
        self.pending = {}

    def store(self):
        put(self.statefile, self.state)

    def advertise(self):
        i = self.id
        cfg = self.conf
        if not cfg["provide"] or (self.d / "disabled").exists():
            return
        ad = [
            self.net,
            SERVICE,
            1,
            i,
            self.book["members"][i]["generation"],
            1,
            self.now + 180_000_000,
        ]
        put(self.mail / key(i), [ad, sign(self.work, "ad", ad)])

    def ads(self):
        found = {}
        for i, m in enumerate(self.book["members"][:3]):
            p = self.mail / key(i)
            if i == self.id or not p.exists() or p.stat().st_size > 1024:
                continue
            ad, s = read(p)
            if (
                ad[:6] != [self.net, SERVICE, 1, i, m["generation"], 1]
                or m["status"] != "active"
                or m["root"] == self.book["members"][self.id]["root"]
                or not self.now < ad[6] <= self.now + 180_000_000
            ):
                continue
            if valid(m["work"], "ad", ad, s):
                found[i] = ad
        return found

    def service(self):
        if not self.conf["provide"] or (self.d / "disabled").exists():
            return
        for p in sorted(self.mail.glob("ask-*"))[:96]:
            rid = p.name[4:]
            if rid in self.state["seen"] or p.stat().st_size > 8000:
                continue
            self.state["seen"][rid] = True
            req, signature = read(p)
            dep, me, buyer, g, task, baseline, target, deadline, invite = req
            if (
                me != rid
                or dep != self.net
                or self.id not in invite
                or buyer == self.id
            ):
                continue
            self.watch()
            m = self.book["members"][buyer]
            if (
                m["generation"] != g
                or not valid(m["buy"], "request", req, signature)
                or deadline <= self.now
                or deadline > self.now + 30_000_000
            ):
                continue
            start = inspect(task, baseline)
            if not 0 < target < start:
                continue
            fam = family(task)
            load = read(self.d / "load") if (self.d / "load").exists() else 0
            mem = self.state["cost"].setdefault(
                fam, dict(calls=0, wins=0, ms=0, method=self.conf["solver"], failures=0)
            )
            method = mem["method"]
            t0 = cpu()
            plan = [] if load >= 8 else solve(task, method)
            count = inspect(task, plan)
            took = (cpu() - t0) / 1e6
            mem["calls"] += 1
            mem["ms"] += took
            price = min(
                12,
                2
                + self.conf["solver"] % 2
                + load
                + int(mem["ms"] / mem["calls"] > 0.45)
                + int(mem["wins"] * 2 > mem["calls"]),
            )
            log = dict(
                task=digest("task", task),
                id=rid,
                method=method,
                load=load,
                cpu_ms=took,
                sheets=count,
                price=price,
                history=mem.copy(),
            )
            if count == 0 or count > target or load >= 8:
                mem["failures"] += 1
                if mem["failures"] >= 2 and self.arm == "learning" and load < 8:
                    mem["method"] = (mem["method"] + 2) % 4
                    mem["failures"] = 0
                    log["strategy_change"] = (
                        "try alternate" if mem["method"] >= 2 else "rollback"
                    )
                answer = ["decline", rid, self.id]
                bid = [answer, sign(self.work, "decline", answer)]
            else:
                q = [
                    dep,
                    SERVICE,
                    rid,
                    buyer,
                    self.id,
                    self.book["members"][self.id]["generation"],
                    digest("task", task),
                    start,
                    count,
                    price,
                    deadline,
                    0,
                ]
                bid = [q, sign(self.work, "quote", q)]
                put(self.d / ("work-" + rid), [task, plan])
            put(self.d / ("cost-" + rid), log)
            self.store()
            put(self.mail / f"bid-{rid}-{self.id}", bid)
        for p in sorted(self.mail.glob(f"counter-*-{self.id}"))[:96]:
            rid = p.name.split("-")[1]
            owed = self.mail / f"reply-{rid}-{self.id}"
            if owed.exists():
                continue
            c, sig = read(p)
            q, _ = read(self.mail / f"bid-{rid}-{self.id}")
            if len(q) != 12 or not valid(
                self.book["members"][q[3]]["buy"], "counter", c, sig
            ):
                continue
            if c != [digest("quote", q), q[9] - 1, 1] or q[11] != 0:
                continue
            q[9] = max(2, c[1])
            q[11] = 1
            put(owed, [q, sign(self.work, "quote", q)])
        for p in sorted(self.mail.glob(f"accepted-*-{self.id}"))[:96]:
            rid = p.name.split("-")[1]
            if (self.d / f"closed-{rid}").exists():
                continue
            rev = read(p)
            b = self.watch(rev)
            if not b["active"] or b["active"][2] != rid:
                put(self.d / f"closed-{rid}", True)
                continue
            q = b["active"]
            assert q[4] == self.id
            task, plan = read(self.d / ("work-" + rid))
            if self.now >= q[10]:
                continue
            if (self.d / "offline-after-reserve").exists():
                put(self.d / "withdrawn", rid)
                return
            op = digest("quote", q)
            if (self.d / f"signed-{rev+1}.bcs").exists():
                end = rev + 1
            else:
                end = self.broadcast({"Deliver": [op, task, plan]}, q[10])
            self.watch(end)
            if q[6] in self.book["paid"]:
                self.state["cost"][family(task)]["wins"] += 1
                put(self.mail / f"result-{rid}", [plan, end])
            put(self.d / f"closed-{rid}", True)
            self.store()

    def expire(self):
        for marker in list(self.mail.glob("open-*"))[:96]:
            rev, end, op = read(marker)
            if (self.mail / f"ended-{rev}").exists():
                continue
            if time.time_ns() // 1000 + 100000 < end:
                continue
            b = self.watch(rev)
            if b["active"] and digest("quote", b["active"]) == op:
                if self.now < end or self.id != self.conf.get("keeper", 0):
                    continue
                new = self.broadcast({"Expire": op})
                self.watch(new)
            put(self.mail / f"ended-{rev}", True)

    def purchase(self, goal):
        task = goal["task"]
        job = goal["job"]
        arm = self.arm
        started = clock()
        tic = cpu()
        k = digest("task", task)
        fam = family(task)
        stats = self.state["learn"].setdefault(fam, empty())
        reliability = self.state["suppliers"].setdefault(fam, {})
        base = shelf(task)
        before = inspect(task, base)
        plan = base
        local = (cpu() - tic) / 1e6
        seed = int(digest("decision", [k, job])[:10], 16)
        mode = route(task, before, arm, stats, seed)
        if k in self.state["plans"]:
            mode = "reuse"
            plan = self.state["plans"][k]
        reason = mode
        row = dict(
            job=job,
            task=task,
            task_id=k,
            actor=self.id,
            base=base,
            initial=before,
            arm=arm,
            policy="030.1",
            seed=seed,
            options=["local", "reuse", "solicit", "abstain"],
            prior=estimate(stats),
            family=fam,
            local_ms=local,
            limits=goal,
            offers=[],
            advertisements=[],
            price=0,
            paid=0,
            provider=None,
            proof=None,
        )
        receipt = self.d / f"pending-{job}"
        if (
            mode == "solicit"
            and (self.book["cash"][self.id] < 2 or goal["budget"] < 2)
            and not receipt.exists()
        ):
            mode = "local"
            reason = "no budget"
        if mode == "direct":
            for m in self.conf["available"]:
                cand = solve(task, m)
                n = inspect(task, cand)
                if n and n < inspect(task, plan):
                    plan = cand
        if mode == "solicit" or receipt.exists():
            if receipt.exists():
                row, req, chosen, rev = read(receipt)
                rid = req[1]
            else:
                self.watch()
                found = self.ads()
                eligible = list(found)
                if arm == "fixed":
                    eligible = eligible[:1]
                row["advertisements"] = list(found.values())
                rid = digest("request", [self.net, self.id, job, k, self.book["rev"]])
                until = self.now + goal["ttl_us"]
                req = [
                    self.net,
                    rid,
                    self.id,
                    self.book["members"][self.id]["generation"],
                    task,
                    base,
                    before - 1,
                    until,
                    eligible,
                ]
                put(self.mail / f"ask-{rid}", [req, sign(self.buy, "request", req)])

                def complete(kind, ids):
                    return all((self.mail / f"{kind}-{rid}-{i}").exists() for i in ids)

                try:
                    wait(lambda: complete("bid", eligible), 4.0)
                except TimeoutError:
                    row["timeout"] = True
                counters = []
                for i in eligible:
                    path = self.mail / f"bid-{rid}-{i}"
                    if not path.exists():
                        continue
                    q, s = read(path)
                    if len(q) != 12 or not valid(
                        self.book["members"][i]["work"], "quote", q, s
                    ):
                        continue
                    if q[9] > 2 and arm != "fixed":
                        c = [digest("quote", q), q[9] - 1, 1]
                        counters.append(i)
                        put(
                            self.mail / f"counter-{rid}-{i}",
                            [c, sign(self.buy, "counter", c)],
                        )
                try:
                    wait(lambda: complete("reply", counters), 0.55)
                except TimeoutError:
                    pass
                for i in eligible:
                    path = self.mail / f"reply-{rid}-{i}"
                    if not path.exists():
                        path = self.mail / f"bid-{rid}-{i}"
                    if not path.exists() or path.stat().st_size > 1024:
                        continue
                    q, s = read(path)
                    m = self.book["members"][i]
                    if (
                        len(q) != 12
                        or q[:8]
                        != [
                            self.net,
                            SERVICE,
                            rid,
                            self.id,
                            i,
                            m["generation"],
                            k,
                            before,
                        ]
                        or not 0 < q[8] < before
                        or not 1 <= q[9] <= 12
                        or q[10] != until
                        or q[11] not in (0, 1)
                    ):
                        continue
                    if valid(m["work"], "quote", q, s):
                        row["offers"].append([q, s])
                cap = min(goal["budget"], self.book["cash"][self.id], 12)
                row.update(
                    cap=cap, measured=json.loads(raw(reliability)), rounds=len(counters)
                )
                winner = choose(
                    row["offers"], reliability, cap, before, arm == "learning"
                )
                chosen = None
                if winner:
                    score, _, chosen = winner
                    row.update(expected=-score, provider=chosen[4], price=chosen[9])
                    signature = next(s for q, s in row["offers"] if q == chosen)
                    rev = self.book["rev"] + 1
                    put(receipt, [row, req, chosen, rev])
                    self.broadcast({"Open": [chosen, signature, task, base]}, until)
                else:
                    reason = "decline"
            if chosen:
                seller = chosen[4]
                op = digest("quote", chosen)
                self.watch(rev)
                put(self.mail / f"open-{rev}", [rev, chosen[10], op])
                put(self.mail / f"accepted-{rid}-{seller}", rev)
                if (self.d / "stop-after-open").exists():
                    put(self.d / "withdrawn", rid)
                    wait(lambda: (self.d / "resume").exists(), 120)

                def ready():
                    if (self.mail / f"result-{rid}").exists() or (
                        self.mail / f"ended-{rev}"
                    ).exists():
                        return True
                    self.expire()

                wait(ready, 90)
                b = self.watch(rev + 1)
                result = self.mail / f"result-{rid}"
                if k in b["paid"]:
                    plan, version = read(result)
                    assert 0 < inspect(task, plan) <= chosen[8]
                    row["paid"] = chosen[9]
                    reason = "purchase"
                else:
                    reason = "refund"
                row["proof"] = dict(
                    open=rev,
                    closed=rev + 1,
                    tx=read(self.mail / f"tx-{rev+1}.json")[1],
                    version=self.version,
                    operation=op,
                )
                put(self.mail / f"ended-{rev}", True)
                if (self.d / "crash-before-inventory").exists() and not (
                    self.d / "crashed"
                ).exists():
                    put(self.d / "crashed", True)
                    os._exit(71)
        t = cpu()
        sheets = inspect(task, plan)
        verify = (cpu() - t) / 1e6
        assert not before or 0 < sheets <= before
        elapsed = (clock() - started) / 1e6
        row.update(
            action=reason,
            plan=plan,
            sheets=sheets,
            elapsed_ms=elapsed,
            cpu_ms=(cpu() - tic) / 1e6,
            verify_ms=verify,
            inventory=[self.state["stock"], self.state["stock"] - sheets],
            saved=before - sheets,
            used=bool(sheets),
            on_time=bool(sheets and elapsed < goal["deadline_ms"]),
        )
        if sheets:
            self.state["plans"][k] = plan
            self.state["stock"] -= sheets
            self.state["next"] = [job, k, plan, self.state["stock"]]
        if mode == "solicit":
            for s in [stats] + (
                [reliability.setdefault(str(row["provider"]), empty())]
                if row["provider"] is not None
                else []
            ):
                s["n"] += 1
                s["ms"] += elapsed
                s["saved"] += before - sheets
                s["hits"] += int(row["paid"] > 0)
                s["paid"] += row["paid"]
                s["late"] += int(not row["on_time"])
                s["verification"] += verify
        self.state["results"][str(job)] = row
        self.store()
        put(self.d / f"done-{job}", row)

    def main(self):
        self.start()
        self.advertise()
        start = time.monotonic()
        while time.monotonic() - start < 420 and not (self.d / "stop").exists():
            self.expire()
            self.service()
            for p in sorted(self.d.glob("goal-*")):
                goal = read(p)
                job = str(goal["job"])
                if job in self.state["results"]:
                    if not (self.d / f"done-{job}").exists():
                        put(self.d / f"done-{job}", self.state["results"][job])
                    continue
                if (
                    self.conf.get("earn_first")
                    and not (self.d / f"pending-{job}").exists()
                    and self.book["retained"][self.id] < 2
                ):
                    continue
                self.purchase(goal)
            time.sleep(0.035)


if __name__ == "__main__":
    Agent(sys.argv[1]).main()
