"""Single principal and durable outbox. The operator never sees a signing key."""

from contract import *
from planning import options, check_lot, survey as by_width


def survey(worker):
    # The contract orders rows by quantity, then width.
    table = by_width(worker)
    return [table[10 * w + n] for n in range(10) for w in range(10)]


def post(w, name, value, work=False):
    envelope = [w.net, w.id, value]
    put(w.mail / name, [envelope, sign(w.work if work else w.buy, name, envelope)])


def fetch(w, name, i, work=False):
    e, s = read(w.mail / name)
    assert e[:2] == [w.net, i]
    assert valid(w.book["members"][i]["work" if work else "buy"], name, e, s)
    return e[2]


def discover(w, tick):
    menu = read(w.mail / f"signal-{tick}")
    assert len(menu) <= 3 and all(i in range(3) for i in menu)
    jobs = {}
    offers = {}
    for i in menu:
        if i and (w.mail / f"expired-{tick}-{i}").exists():
            # A missing quote cannot bind the absent owner or its resources.
            continue
        name = f"bid-{tick}-{i}"
        wait(lambda: (w.mail / name).exists())
        j, price, expiry = fetch(w, name, i)
        assert w.now < expiry <= w.now + 31000000 and 0 <= price <= 5
        if j:
            assert j[1] == i and j[3] <= tick < j[4] and j[0] not in jobs
            jobs[j[0]] = j
        if i and price:
            offers[i] = price
    return jobs, offers


def evaluate(w, command):
    b = w.book
    net, r, a, g, p, end, action = command
    assert (
        net == w.net
        and r == b["rev"] + 1
        and a == p
        and g == b["members"][a]["generation"]
    )
    assert w.now < end <= w.now + 31000000 and not b["active"]
    tag, x = next(iter(action.items()))
    assert len(action) == 1
    if tag == "Survey":
        f, grid = x
        assert a == 0 and f in (1, 2) and not b["surveyed"][f - 1] and grid == survey(f)
        return [(0, False), (f, True)]
    if tag == "Hold":
        lot, deadline = x
        assert a == 0 and w.now < deadline <= end
        jobs, offers = discover(w, lot[2])
        needed = check_lot(lot, b["inventory"], jobs, offers)
        for j in needed:
            assert sum(p[8] + 1 for p in lot[3] if p[1] == j) <= b["cash"][j]
        return [(i, False) for i in needed]
    if tag == "Rescue":
        k, f, h, d = x
        part = next(v for v in b["inventory"]["wip"] if v[0] == k)
        assert a == part[1] and f != part[6] and part[5] & (1 << (f - 1))
        assert part[7] <= h < part[4] and not b["inventory"]["finish"][f - 1] >> h & 1
        assert w.now < d <= end and part[8] >= w.conf["floor"]
        return [(a, False)] + ([] if a == f else [(f, False)])
    if tag == "Shift":
        from study import inspect_schedule

        n, count, lots, seal = x
        assert w.conf["mode"] == "study" and a == 0 and b["shift"] + 1 == n
        bundle = read(w.d / f"shift-{n}")
        assert digest("shift", bundle) == seal
        inspect_schedule(bundle, count, lots)
        return [(j, k) for j in range(3) for k in (False, True)]
    raise ValueError("mandate")


def approve(w, c):
    signers = evaluate(w, c)
    r = c[1]
    for i, work in signers:
        if w.id == i:
            path = w.d / f"vote-{r}-{int(work)}"
            if path.exists():
                assert read(path) == c
            else:
                put(path, c)
            put(
                w.mail / path.name.replace("vote-", f"sig-{i}-"),
                sign(w.work if work else w.buy, "intent", c),
            )
    return signers


def propose(w, action):
    r = w.book["rev"] + 1
    c = [
        w.net,
        r,
        w.id,
        w.book["members"][w.id]["generation"],
        w.id,
        w.now + 26000000,
        action,
    ]
    path = w.mail / f"proposal-{r}"
    if path.exists():
        c = read(path)
    else:
        put(path, c)
    signers = approve(w, c)
    files = [w.mail / f"sig-{i}-{r}-{int(work)}" for i, work in signers]
    wait(lambda: all(p.exists() for p in files), 25)
    w.broadcast(c[6], c[5], [read(p) for p in files])
    w.watch(r)


def apply(w):
    for p in w.book["inventory"]["products"]:
        if p[1] != w.id:
            continue
        key = w.d / f"done-{w.book['shift']}-{p[0]}"
        if key.exists():
            assert read(key)["part"] == p
        else:
            if (w.d / "crash").exists():
                os.replace(w.d / "crash", w.d / "crashed")
                os._exit(71)
            put(key, dict(part=p, version=w.version, applied_area=p[2] * 10))


def run(w):
    w.start()
    mode = w.conf["mode"]
    i = w.id
    # Resource owners compute capacity tables in their own sandboxes.
    if i:
        post(w, "grid-" + str(i), survey(i), True)
    while True:
        b = w.book
        r = b["rev"] + 1
        team = b["active"]
        if mode != "study" or b["shift"] == 0:
            apply(w)
        if not (w.d / "seen").exists() or read(w.d / "seen") != r - 1:
            put(w.d / "seen", r - 1)
        if (w.mail / f"tx-{r}.json").exists():
            w.watch(r)
            continue
        if team:
            deadline = team["deadline"]
            todo = [p for p in team["lot"][3] if p[0] not in team["done"]]
            if w.now >= deadline:
                # The highest still-admitted seat through the remaining milestones
                # initiates the deterministic refund. No extra rights are granted.
                last = b["rev"] + len(todo) + int(not team["cut"])
                keeper = max(
                    j
                    for j, m in enumerate(b["members"])
                    if m["status"] == "active" and m["until"] >= last
                )
                if i == keeper:
                    w.broadcast({"Expire": deadline})
                    w.watch(r)
                    continue
            elif not team["cut"] and not i:
                if not (w.d / "pause-cut").exists():
                    w.broadcast({"Cut": deadline})
                    w.watch(r)
                    continue
            elif team["cut"] and todo[0][6] == i and not (w.d / "pause-work").exists():
                w.broadcast({"Finish": [todo[0][0], todo[0][2]]})
                w.watch(r)
                continue
            time.sleep(0.18)
            w.watch()
            continue
        if not all(b["surveyed"]) and not i:
            f = 1 + b["surveyed"][0]
            wait(lambda: (w.mail / f"grid-{f}").exists())
            propose(w, {"Survey": [f, fetch(w, "grid-" + str(f), f, True)]})
            continue
        for path in sorted(w.d.glob("arrival-*")):
            tick = int(path.name.split("-")[-1])
            name = f"bid-{tick}-{i}"
            if not (w.mail / name).exists():
                job, price = read(path)
                if price < w.conf["floor"]:
                    price = 0
                w.watch()
                post(w, name, [job, price, w.now + 26000000])
        prop = w.mail / f"proposal-{r}"
        if prop.exists():
            if mode != "study" or not b["shift"]:
                w.watch()
            if w.book["rev"] != r - 1:
                continue
            c = read(prop)
            if c[2] == i:
                propose(w, c[6])
            else:
                approve(w, c)
                wait(lambda: (w.mail / f"tx-{r}.json").exists())
            continue
        if i:
            for inquiry in w.mail.glob("confirm-*"):
                tick = int(inquiry.name.split("-")[-1])
                response = f"response-{tick}-{i}"
                if (w.mail / f"bid-{tick}-{i}").exists() and not (
                    w.mail / response
                ).exists():
                    post(w, response, read(inquiry), True)
        if not i and mode == "study" and (w.d / f"shift-{b['shift']+1}").exists():
            n = b["shift"] + 1
            bundle = read(w.d / f"shift-{n}")
            if not b["shift"]:
                w.watch()
            propose(
                w,
                {
                    "Shift": [
                        n,
                        bundle["stock"],
                        bundle["lots"],
                        digest("shift", bundle),
                    ]
                },
            )
            continue
        if not i and all(b["surveyed"]):
            inv = b["inventory"]
            rescued = False
            for p in inv["wip"]:
                if p[1] != i or p[5] != 3:
                    continue
                f = 3 - p[6]
                h = next(
                    (j for j in range(p[7], p[4]) if not inv["finish"][f - 1] >> j & 1),
                    None,
                )
                if h:
                    w.watch()
                    propose(w, {"Rescue": [p[0], f, h, w.now + 20000000]})
                    rescued = True
                    break
            if rescued:
                continue
            for path in sorted(w.mail.glob("signal-*")):
                tick = int(path.name.split("-")[-1])
                rec = w.d / f"plan-{tick}.report"
                if rec.exists():
                    continue
                w.watch()
                if mode == "withdraw":
                    challenge = os.urandom(16).hex()
                    put(w.mail / f"confirm-{tick}", challenge)
                    for j in read(path):
                        if not j:
                            continue
                        name = f"response-{tick}-{j}"
                        try:
                            wait(lambda: (w.mail / name).exists(), 1.6)
                            assert fetch(w, name, j, True) == challenge
                        except TimeoutError:
                            put(w.mail / f"expired-{tick}-{j}", challenge)
                    w.watch()
                jobs, offers = discover(w, tick)
                busy = {
                    (f, h)
                    for f in (1, 2)
                    for h in range(63)
                    if inv["finish"][f - 1] >> h & 1
                }
                alts = options(list(jobs.values()), tick, inv["stock"], busy, offers)
                solo = options(
                    list(jobs.values()), tick, inv["stock"], busy, offers, "solo"
                )
                choice = alts[0][1] if alts else None
                put(
                    rec,
                    dict(
                        policy="rolling-1",
                        jobs=jobs,
                        offers=offers,
                        independent=solo[:1],
                        feasible=alts[:5],
                        selected=choice,
                        alternative="wait or decline",
                    ),
                )
                if choice:
                    propose(w, {"Hold": [choice, w.now + w.conf["ttl"]]})
                break
        time.sleep(0.045)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("checks required")
    run(Wallet(sys.argv[1]))
