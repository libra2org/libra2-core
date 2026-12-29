"""Independent AgentExchange services. Each process runs one role with a private journal."""

import traceback, shutil
from ledger import *
from contract import schema
from skills import NAMES, work, inspect

VENDORS = ("mill", "yard")
DIRS = ("north", "south")


def buyer(actor):
    require(actor in C["buyers"])
    return actor[-1]


def deal(packet, actor):
    seller = packet["body"]["actor"]
    require(seller in VENDORS)
    d = open_fact(packet, "agreement", seller)
    require(
        d["buyer"] == actor and d["seller"] == seller and d["due"] > now() and d["fee"] == 80000
    )
    return d


def description():
    return seal(
        "descriptor",
        dict(
            version="1",
            categories=NAMES,
            issuer=ME,
            payout=ADDR[ME],
            chain=C["domain"],
            input="skills.v1",
            output="result.v1",
            capacity=10,
            concurrency=1,
            deadline=120,
            price="per-job LBT octas",
            assurance="test software",
            confidentiality="private transport",
            retention="local study",
            refund="undelivered at expiry",
            dispute="lock until waiver",
            verification="independent inspect",
            resources="8 pieces, 10 remnants",
            revocation="catalog replacement",
            license="single application",
        ),
    )


def publish():
    desc = description()
    native("catalog", ADDR[ME], 1, digest(desc))
    for d in DIRS:
        direct(d, "capability.publish", desc)


def vendor(actor, m, p):
    variant = VENDORS.index(ME)
    if m == "service.evaluate":
        skill = p["skill"]
        return seal(
            "sample",
            dict(
                **work(skill, p["input"], variant),
                skill=skill,
                price=30000 + variant * 4000,
                job=digest(p)
            ),
        )
    if m == "quote.request":
        demand = open_fact(p, "demand", "customer")
        require(demand["buyer"] == actor)
        key = digest(p)
        if get("offer/" + key):
            return get("offer/" + key)
        # Independent inventory replenishment for this opportunity, no solver privilege.
        stock = [69 + secrets.randbelow(16 + 15 * variant) for _ in demand["items"]]
        price = 185000 + sum(stock) * 185 + secrets.randbelow(55000) + 1200 * len(facts("supply/"))
        return save(
            "offer/" + key,
            seal(
                "quote",
                dict(
                    id=key,
                    buyer=actor,
                    seller=ME,
                    stock=stock,
                    price=price,
                    fee=80000,
                    due=now() + 240,
                    skill=1,
                    criterion="fewer fresh bars",
                ),
            ),
        )
    if m == "agreement.accept":
        q = open_fact(p["quote"], "quote", ME).copy()
        require(
            q["buyer"] == actor
            and get("offer/" + q["id"]) == p["quote"]
            and 95 * q["price"] <= 100 * p["bid"] <= 100 * q["price"]
        )
        q["price"] = p["bid"]
        return save("deal/" + q["id"], seal("agreement", q))
    if m == "delivery.produce":
        d = deal(p["agreement"], actor)
        k = d["id"]
        require(
            d["seller"] == ME and k == digest(p["demand"]) and get("deal/" + k) == p["agreement"]
        )
        owner = "wallet" + buyer(actor)
        r = order(owner, k)
        require(
            r["terms"] == "0x" + digest(p["agreement"])
            and int(r["stage"]) == 1
            and int(r["price"]) == d["price"]
            and int(r["fee"]) == d["fee"]
            and int(r["seller"], 16) == int(ADDR[ME], 16)
        )
        result = work(
            "cut", dict(items=p["demand"]["body"]["data"]["items"], stock=d["stock"]), variant
        )
        artifact = save("supply/" + k, seal("delivery", dict(id=k, **result)))
        native("deliver", ADDR[owner], k, digest(p["agreement"]), digest(artifact))
        return artifact
    raise ValueError("vendor operation")


def inspect_delivery(actor, p):
    d = deal(p["agreement"], actor)
    a = open_fact(p["delivery"], "delivery", d["seller"])
    demand = open_fact(p["demand"], "demand", "customer")
    require(a["id"] == d["id"] == digest(p["demand"]) and demand["buyer"] == actor)
    items = demand["items"]
    local = work("cut", dict(items=items, stock=[]), 0)
    saved = len(local["result"]) - inspect(items, d["stock"], a["result"])
    require(saved >= demand["minimum"] and d["price"] + d["fee"] <= demand["budget"])
    return d, saved


def serve(actor, m, p, gate):
    n = buyer(actor)
    owner = "wallet" + n
    if ME in DIRS and m == "market.discover":
        live = []
        for v in facts("descriptor/"):
            issuer = v["body"]["actor"]
            state = book(issuer)
            if (
                state["active"]
                and not state["stopped"]
                and state["catalog"] == "0x" + digest(v)
                and p["skill"] in open_fact(v, "descriptor", issuer)["categories"]
            ):
                live.append(v)
        return dict(descriptors=live)
    if ME in VENDORS:
        return vendor(actor, m, p)
    if ME == "customer" and m == "market.demand":
        history = [r for r in facts("applied/") if r["buyer"] == actor]
        i = len(history)
        if i and (i >= 2 or history[-1]["benefit"] <= history[-1]["sale"]):
            return dict(decline=1)
        lo = 26 if i else 54
        pieces = [lo + secrets.randbelow(70 - lo) for _ in range(3 + secrets.randbelow(4))]
        return save(
            "demand/" + actor + str(i),
            seal(
                "demand",
                dict(
                    nonce=secrets.token_hex(16),
                    buyer=actor,
                    items=pieces,
                    budget=550000,
                    minimum=1,
                    deadline=now() + 360,
                    repeat=i,
                    unit=600000,
                ),
            ),
        )
    if ME == owner and m == "org.capacity":
        return affordability(ME, p["seller"], 1)
    if ME == owner and m == "intent.authorize":
        d = deal(p["agreement"], actor)
        demand = open_fact(p["demand"], "demand", "customer")
        require(
            demand["buyer"] == actor
            and d["id"] == digest(p["demand"])
            and d["price"] + d["fee"] <= demand["budget"]
            and d["due"] <= demand["deadline"]
            and d["skill"] == 1
        )
        k = d["id"]
        funds = affordability(ME, d["seller"], d["skill"])
        require(
            funds["remaining"] >= d["price"] + d["fee"]
            and funds["vendor"] >= d["price"]
            and funds["review"] >= d["fee"]
        )
        terms = digest(p["agreement"])
        native(
            "reserve",
            ADDR[ME],
            1,
            k,
            terms,
            ADDR[d["seller"]],
            ADDR["verifier"],
            ADDR["customer"],
            1,
            d["price"],
            d["fee"],
            d["due"],
        )
        return save(
            "warrant/" + k,
            seal(
                "ticket",
                dict(
                    buyer=actor,
                    id=k,
                    owner=owner,
                    terms=terms,
                    spare="spare" + n,
                    amount=d["price"] + d["fee"],
                    generation=1,
                ),
            ),
        )
    if ME == "verifier" and m == "verification.check":
        d, saved = inspect_delivery(actor, p)
        k = d["id"]
        require(order(owner, k)["terms"] == "0x" + digest(p["agreement"]))
        proof = seal("check", dict(id=k, saved=saved, hash=digest(p["delivery"])))
        native("certify", ADDR[owner], k, digest(p["delivery"]), digest(proof), d["price"])
        return save("checked/" + k, proof)
    if ME in ("relay", "observer"):
        t = open_fact(p, "ticket", owner)
        require(t["owner"] == owner and t["buyer"] == actor)
        k = t["id"]
        if ME == "relay" and m == "settlement.replay":
            require(get("submitted/" + k) == digest(p))
            return dict(
                rejected=1 - native("settle", ADDR[owner], k, t["terms"], ok=False)["success"]
            )
        if ME == "relay" and m == "intent.submit":
            save("submitted/" + k, digest(p))
            info = native("settle", ADDR[owner], k, t["terms"])
            return dict(status="settled", version=info["version"])
        if ME == "observer" and m == "evidence.lookup":
            r = order(owner, k)
            require(r["terms"] == "0x" + t["terms"])
            return dict(stage=int(r["stage"]), terms=t["terms"], id=k)
        if ME == "observer" and m == "recovery.inspect":
            require(gate == t["spare"])
            for _ in range(100):
                states = [order(owner, k, i) for i in range(5)]
                if all(r == states[0] for r in states) and int(states[0]["stage"]) == 4:
                    break
                time.sleep(0.1)
            else:
                return dict(status="held")
            r = states[0]
            require(
                int(r["generation"]) == t["generation"]
                and r["terms"] == "0x" + t["terms"]
                and int(r["payment"]) + int(r["fee"]) == t["amount"]
            )
            return seal(
                "observation", dict(status="settled", artifact=r["artifact"][2:], id=k, seats=5)
            )
    if ME == "customer" and m == "delivery.consume":
        d, saved = inspect_delivery(actor, p)
        k = d["id"]
        r = order(owner, k)
        require(
            int(r["stage"]) == 4
            and r["artifact"] == "0x" + digest(p["delivery"])
            and r["terms"] == "0x" + digest(p["agreement"])
        )
        if get("applied/" + k):
            return get("applied/" + k)
        value = min(1200000, saved * 600000)
        native("purchase", ADDR[owner], k, digest(p["delivery"]), value)
        return save(
            "applied/" + k, dict(buyer=actor, benefit=saved * 800000, sale=value, saved=saved, id=k)
        )
    raise ValueError("wrong actor or method")


def trial(actor, p):
    require(actor == "pilot")
    org = ADDR["trial"]
    op = p["op"]
    require(
        op
        in {
            "trial": ["close", "restrict", "succeed", "found"],
            "g0": ["vote"],
            "g1": ["vote"],
            "successor": ["catalog"],
        }[ME]
    )
    if op == "found":
        provision()
    elif op == "vote":
        native(op, org, 2, ADDR["successor"], ok=p["ok"])
    elif op == "succeed":
        native(op, org, 2, ok=p["ok"])
    elif op == "catalog":
        native(op, org, 3, digest("replacement"))
    elif op == "restrict":
        native(op, org)
    else:
        native("close", ok=p["ok"])
    return dict(done=1)


def run_trial():
    def call(who, op, ok=1):
        direct(who, "org.exercise", dict(op=op, ok=ok))

    call("trial", "found")
    org = ADDR["trial"]
    first = digest("one")

    def reserve(k, price, ok, seller="mill", fee=80000):
        native(
            "reserve",
            org,
            1,
            k,
            digest("terms"),
            ADDR[seller],
            ADDR["verifier"],
            ADDR["customer"],
            1,
            price,
            fee,
            now() + 6,
            ok=ok,
        )

    reserve(first, 340000, True)
    reserve(digest("two"), 340000, False, "yard")
    reserve(digest("vendor"), 20000, False, fee=30000)
    reserve(digest("review"), 10000, False, "yard")
    second = digest("parallel")
    reserve(second, 120000, True, "yard", 30000)
    reserve(first, 100000, False)
    call("trial", "close", 0)
    call("trial", "restrict")
    reserve(digest("three"), 100000, False)
    call("g0", "vote")
    call("g0", "vote", 0)
    call("trial", "succeed", 0)
    call("g1", "vote")
    while now() < int(book("trial")["ready"]):
        time.sleep(0.3)
    call("trial", "succeed")
    native("catalog", org, 3, digest("old"), ok=False)
    call("successor", "catalog")
    while now() < int(order("trial", first)["due"]):
        time.sleep(0.3)
    native("cancel", org, first)
    while now() < int(order("trial", second)["due"]):
        time.sleep(0.3)
    native("cancel", org, second)
    call("trial", "close")


def dispatch(req):
    b = req["body"]
    a, m, p = b["actor"], b["method"], b["params"]
    schema(m, p)
    if m == "org.exercise":
        return trial(a, p)
    if ME == "broadcast" and m == "intent.broadcast":
        return broadcast(a, p)
    if ME in DIRS and m == "capability.publish":
        require(a in VENDORS)
        d = open_fact(p, "descriptor", a)
        require(d["payout"] == ADDR[a] and book(a)["catalog"] == "0x" + digest(p))
        save("descriptor/" + a, p)
        return dict(registered=digest(p))
    require(m == "market.relay")
    inner = link.validate(p, dict(C, actor=a), C["peers"][p["body"]["actor"]]["cert"])
    who = inner["actor"]
    n = buyer(who)
    require(a in ("gate" + n, "spare" + n) and inner["params"]["peer"] == ME)
    schema(inner["method"], inner["params"]["input"])
    value = record(p, lambda: serve(who, inner["method"], inner["params"]["input"], a))
    schema(inner["method"], value, True)
    return value


def respond(req):
    try:
        return record(req, lambda: dispatch(req))
    except Exception as e:
        traceback.print_exc()
        return {"error": type(e).__name__}


def route(req):
    b = req["body"]
    require(b["actor"] == "buyer" + ME[-1])
    if b["method"] == "link.negotiate":
        require(link.VERSION in b["params"]["versions"])
        return dict(version=link.VERSION, profile="AgentExchange", limit=link.BOUND)
    if b["method"] == "agent.describe":
        return dict(agent=ME, authority="relay")
    if b["method"] == "receipt.events":
        return dict(events=facts("event/")[p0(b) :][:8])
    p = b["params"]
    dest = p["peer"]
    require(
        dest in DIRS + VENDORS + ("customer", "relay", "observer", "verifier", "wallet" + ME[-1])
    )
    pair = link.transmit(D, PORT[dest], dest, "market.relay", req)
    save("event/" + b["id"], [b["method"], digest(pair)])
    return dict(pair=pair)


def p0(b):
    cursor = b["params"]["cursor"]
    require(type(cursor) == int and cursor >= 0)
    return cursor


def gateway():
    n = int(ME[-1])
    primary = ME.startswith("gate")
    if not primary:
        # Only the enrolled buyer may start this replacement. No shared disk.
        def activate(q):
            b = q["body"]
            require(b["actor"] == "buyer" + str(n) and b["method"] == "recovery.activate")
            ticket = open_fact(b["params"], "ticket", "wallet" + str(n))
            require(ticket["buyer"] == b["actor"] and ticket["spare"] == ME)
            save("activation", digest(b["params"]))
            raise SystemExit

        try:
            link.listen(D, C["activate"][ME], activate)
        except SystemExit:
            pass
    lang = LANG[(n + int(not primary)) % 3]
    child = sp.Popen(client(lang, ME), stdin=sp.PIPE, stdout=sp.PIPE)
    require(child.stdout.readline() == b"READY\n")
    print("READY", flush=True)
    while True:
        q = link.decode(child.stdout.readline(65536).removesuffix(b"\n"))
        try:
            value = record(q, lambda: route(q))
        except Exception as e:
            traceback.print_exc()
            value = dict(error=type(e).__name__)
        if primary and q["body"]["method"] == "intent.submit" and "pair" in value:
            require(value["pair"][1]["body"]["result"]["status"] == "settled")
            db.close()
            # This directory was created exclusively for this disposable gateway.
            folder = Path.cwd()
            require(folder.name == ME and folder.parent.name == "peers" and ME == "gate" + str(n))
            for name in (
                "tls.der",
                "tls.pem",
                "certificate.pem",
                "certificate.der",
                "signer",
                "ca.der",
                "config.json",
                "state.sqlite",
                "private.sb",
            ):
                (folder / name).unlink()
            os.chdir("/")
            folder.rmdir()
            child.kill()
            child.wait(5)
            return
        child.stdin.write(encode(value) + b"\n")
        child.stdin.flush()


if __name__ == "__main__":
    if ME == "pilot":
        run_trial()
    elif ME.startswith(("gate", "spare")):
        gateway()
    else:
        if ME in VENDORS + ("verifier",) or ME.startswith("wallet"):
            provision()
        if ME in VENDORS:
            publish()
        link.listen(D, PORT[ME], respond)
