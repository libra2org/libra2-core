"""An unprivileged planner and durable consumer. No access to economic keys."""

from wire13 import *
from skills import inspect, pack

n = int(ME[-1])
lang = LANG[n // 3]
gate = "gate" + str(n)
owner = "wallet" + str(n)


def call(m, peer="", p=None):
    data = {"peer": peer, "input": p or {}} if peer else p
    result = sp.run(
        client(lang, gate) + [gate],
        input=encode([m, data]) + b"\n",
        capture_output=True,
        timeout=58,
    )
    if result.returncode:
        print(m, result.stderr[-400:], file=sys.stderr)
        raise ConnectionError(m)
    q, r = json.loads(result.stdout)
    v = link.accept(C, gate, q, r)
    save("dialog/" + q["body"]["id"], [q, r])
    if peer:
        a, b = v["pair"]
        require(a["body"]["params"] == q and a["body"]["to"] == peer)
        verify(a, C["peers"][gate]["key"])
        v = link.accept(C, peer, a, b)
    require("error" not in v, str((peer, m, v))[:240])
    return v


def hello():
    require(call("link.negotiate", p=dict(versions=[link.VERSION]))["version"] == link.VERSION)


def replace(ticket):
    global gate
    gate = "spare" + str(n)
    try:
        link.transmit(D, C["activate"][gate], gate, "recovery.activate", ticket)
    except (ConnectionError, ValueError):
        pass
    for _ in range(20):
        time.sleep(0.25)
        try:
            hello()
            return
        except ConnectionError:
            pass
    raise TimeoutError(gate)


def purchase(i):
    start = time.monotonic()
    request = call("market.demand", "customer")
    if "decline" in request:
        return
    demand = open_fact(request, "demand", "customer")
    key = digest(request)
    local = pack(demand["items"], [])
    providers = {}
    for directory in ("north", "south"):
        try:
            ds = call("market.discover", directory, dict(skill="cut"))
        except (ValueError, ConnectionError):
            continue
        for packet in ds["descriptors"]:
            a = packet["body"]["actor"]
            d = open_fact(packet, "descriptor", a)
            require(d["payout"] == ADDR[a] and "cut" in d["categories"])
            require(providers.setdefault(a, packet) == packet)
    offers = []
    for a in providers:
        packet = call("quote.request", a, request)
        q = open_fact(packet, "quote", a)
        require(q["id"] == key and q["buyer"] == ME and q["seller"] == a)
        predicted = pack(demand["items"], q["stock"])
        saving = len(local) - inspect(demand["items"], q["stock"], predicted)
        cost = q["price"] + q["fee"]
        profit = min(1200000, saving * demand["unit"]) - cost
        if profit > 0 and cost <= demand["budget"] and saving >= demand["minimum"]:
            offers.append((profit, a, cost, packet))
    if not offers:
        return save("refusal/" + key, demand)
    profit, a, cost, best = max(offers)
    price = best["body"]["data"]["price"]
    funds = call("org.capacity", owner, dict(seller=a))
    if funds["remaining"] < cost or funds["vendor"] < price or funds["review"] < cost - price:
        return save("refusal/" + key, demand)
    bid = (price * 97) // 100
    agreement = call("agreement.accept", a, dict(quote=best, bid=bid))
    terms = open_fact(agreement, "agreement", a)
    require(terms == dict(best["body"]["data"], price=bid))
    p = dict(agreement=agreement, demand=request)
    ticket = call("intent.authorize", owner, p)
    t = open_fact(ticket, "ticket", owner)
    require(t["terms"] == digest(agreement) and t["id"] == key and t["buyer"] == ME)
    save("portable/" + key, ticket)
    p["delivery"] = call("delivery.produce", a, p)
    artifact = open_fact(p["delivery"], "delivery", a)
    proof = open_fact(call("verification.check", "verifier", p), "check", "verifier")
    require(proof["id"] == key and proof["hash"] == digest(p["delivery"]))
    try:
        call("intent.submit", "relay", ticket)
        require(i > 0, "expected loss")
    except ConnectionError:
        require(i == 0)
        replace(get("portable/" + key))
    recovered = open_fact(call("recovery.inspect", "observer", ticket), "observation", "observer")
    require(
        recovered["status"] == "settled"
        and recovered["id"] == key
        and recovered["artifact"] == digest(p["delivery"])
    )
    if not i:
        require(call("settlement.replay", "relay", ticket) == dict(rejected=1))
        require(call("evidence.lookup", "observer", ticket)["stage"] == 4)
    used = inspect(demand["items"], terms["stock"], artifact["result"])
    require(len(local) - used == proof["saved"])
    # Consumer output is a durable cutting queue keyed by logical intent.
    save("queue/" + key, artifact["result"])
    sale = call("delivery.consume", "customer", p)
    require(sale == call("delivery.consume", "customer", p))
    row = dict(
        client=lang,
        gateway=LANG[n % 3],
        replacement=LANG[(n + 1) % 3],
        round=i,
        local=len(local),
        used=used,
        seller=a,
        ask=price,
        bid=bid,
        fee=terms["fee"],
        offers=[[a, c] for _, a, c, _ in offers],
        net=sale["sale"] - t["amount"],
        elapsed_ms=round((time.monotonic() - start) * 1000),
        **sale
    )
    save("trade/" + key, row)
    print(json.dumps(row), flush=True)


def samples():
    # Non-binding metered previews. Combine disjoint partitions, schedule the queue
    # and compare two independent estimates of the customer's purchasing limit.
    rows = []
    total = 0
    for j, a in enumerate(("mill", "yard")):
        for skill, job, expected in [
            ("inspect", dict(items=[32, 41], stock=[], bins=[[32, 41]]), 1),
            ("schedule", dict(durations=[13, 2, 7]), [1, 2, 0]),
            (
                "batch",
                dict(interval=[j * 50000, (j + 1) * 50000]),
                sum(pow(i, 2, 997) for i in range(j * 50000, (j + 1) * 50000)),
            ),
            (
                "extract",
                dict(text="Order 72 needs six bars. Spend at most 480 units for the entire lot."),
                dict(limit=480),
            ),
        ]:
            req = dict(skill=skill, input=job)
            try:
                val = open_fact(call("service.evaluate", a, req), "sample", a)
                require(val["job"] == digest(req) and val["skill"] == skill)
                good = val["result"] == expected
                if good and skill == "batch":
                    total += val["result"]
                rows.append(dict(peer=a, accepted=int(good), **val))
            except (ValueError, ConnectionError):
                rows.append(dict(peer=a, skill=skill, accepted=0))
    require(total == sum(pow(i, 2, 997) for i in range(100000)))
    save("previews", rows)


if __name__ == "__main__":
    hello()
    for i in range(2):
        purchase(i)
    if n == 0:
        samples()
