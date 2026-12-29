"""Fresh independent networks. The driver supplies current offers and bounded faults."""

import sys, time, json
from network import (
    Cell,
    R,
    V,
    now,
    mono,
    put,
    load,
    digest,
    verify,
    replay,
    audit,
    inspect,
)
import goods


def rejected(c, name, action):
    try:
        action()
    except (ValueError, AssertionError, StopIteration) as exc:
        c.log("refusal", test=name, reason=str(exc)[:96], revision=c.b["rev"])
        return
    raise AssertionError(name)


def customer(t):
    return "owner" + str(t[1])


def order(
    i,
    pair=False,
    local=14,
    overhead=0.7,
    value=18,
    partner=False,
    capable=True,
    share=True,
    wait=0,
):
    rows = [[i, i % 2, 7, 10, i % 4, 6, 0]]
    if pair:
        assert not i % 2
        rows.append([i + 1, 1, 5, 10, i % 4, 6, 0])
    return dict(
        rows=rows,
        local=local,
        overhead=overhead,
        value=value,
        partner=partner,
        capable=capable,
        share=share,
        wait_value=wait,
    )


def board(c, overhead):
    result = c.batch(
        lambda r: c.call(r, "ballot", overhead), ["owner2", "issuer", "clock"]
    )
    for i, (v, sig) in zip((2, 7, 8), result):
        verify(c.b["keys"][i], "ballot", [c.net, v], sig)
    c.log("vote", votes=result, overhead=overhead)
    return [v["action"] for v, _ in result]


def plan(c, offer):
    if c.b["org"]:
        if "wind" in board(c, offer["overhead"]):
            c.tx("wind")
            if not any(
                j["terms"][9] and j["phase"] not in ("paid", "cancelled")
                for j in c.b["jobs"]
            ):
                c.tx("close")
    pick = c.call(c.planner, "route", offer)
    c.log("decision", proposal=pick)
    action = pick["action"]
    if action == "form":
        assert board(c, offer["overhead"]) == ["form"] * 3
        c.tx("form")
    elif c.b["phase"] == "OPEN" and len(offer["rows"]) == 2:
        board(c, offer["overhead"])
    return action


def local(c, row):
    v = c.call(customer(row), "local", row)
    verify(c.b["keys"][row[1]], "local", [c.net, row, v["use"]], v["signature"])
    c.local[str(row[0])] = v
    c.log("local", revision=c.b["rev"], row=row, receipt=v)


def bind(c, offer, action, separate=False):
    pair = len(offer["rows"]) == 2
    price = 5 if pair else 10 if action == "exchange" else 9
    i = offer["rows"][0][0]
    org = c.b["org"] if action in ("enterprise", "form") else 0
    rows = [r + [price, i + 1, org] for r in offer["rows"]]
    art = goods.plan(offer["rows"])
    assert goods.verify(offer["rows"], art)["sheets"] == 1
    for supplier, limit in [(2, min(price, 9))] + ([(3, 1)] if price == 10 else []):
        for bid in [limit - 1, limit] if limit > 1 else [1]:
            ans, sig = c.call("owner" + str(supplier), "quote", i, len(rows), bid)
            verify(c.b["keys"][2 if supplier == 2 else 10], "quote", ans, sig)
            assert ans[:5] == [c.net, i, supplier, len(rows), bid]
            c.log("quote", answer=ans, signature=sig)
            if ans[-1] == "accept":
                break
        assert ans[-1] == "accept"
    for t in rows:
        ceiling = min(
            offer["value"], offer["local"] if offer["capable"] else offer["value"]
        )
        sig = c.call(customer(t), "request", rows, ceiling, offer["share"])
        spec = [c.net, rows, ceiling, offer["share"]]
        verify(c.b["keys"][t[1]], "request", spec, sig)
        c.log("requirement", spec=spec, signer=t[1], signature=sig)
    c.tx("reserve" if separate else "bind", rows, digest("artifact", art).hex())
    if separate is True:
        c.tx("start", rows)
    return rows, art


def manufacture(c, rows, art):
    checks = c.batch(
        lambda r: c.call(r, "effect", rows[0], art), ["owner2", "plant", "custody"]
    )
    assert checks[0] == checks[1] == checks[2]
    c.log("effect", sheet=rows[0][8], rows=rows, quality=checks[0], artifact=art)


def apply(c, t, art, restart=False):
    owner = customer(t)
    receipt = c.call(owner, "effect", t, art)
    if restart:
        c.kill(owner)
        c.rejoin(owner)
        assert c.call(owner, "effect", t, art) == receipt
        c.log("consumer restart", demand=t[0])
    c.bundles[str(t[0])] = receipt
    c.log("applied", demand=t[0], use=receipt["use"])


def serve(c, offer, loss=False, separate=False):
    action = plan(c, offer)
    if action in ("decline", "wait"):
        return action
    if action == "local":
        for r in offer["rows"]:
            local(c, r)
        return action
    rows, art = bind(c, offer, action, separate)
    if loss:
        c.kill(c.planner)
        c.planner = "replacement"
        c.rejoin(c.planner)
        snap = c.call(c.planner, "reconstruct")
        assert (
            snap["revision"] == c.b["rev"]
            and snap["claims"]
            and snap["cash"] == c.b["cash"]
        )
        alt = c.call(c.planner, "route", dict(offer, local=1))
        assert alt["action"] == "hold"
        c.log("replacement", state=snap, cheaper=alt)
        rejected(
            c,
            "duplicate local",
            lambda: c.call(customer(rows[0]), "local", rows[0][:7]),
        )
    manufacture(c, rows, art)
    if separate:
        c.tx("deliver", rows)
    for t in rows:
        apply(c, t, art, loss and t == rows[0])
    c.tx("pay", rows)
    if loss:
        rejected(c, "duplicate pay", lambda: c.sign("pay", rows))
    return action


def run(label, kind="native"):
    dest = R / (kind + "-" + label + ".json")
    if dest.exists():
        d = load(dest)
        assert audit(R / d["folder"]) == d["result"]
        return d
    c = Cell(label, kind)
    try:
        c.setup()
        if label == "smoke":
            serve(c, order(0, True))
        else:
            world(c, label)
        c.finish()
        result = dict(folder=c.name, mechanism=kind, result=c.b)
        put(dest, result)
        return result
    finally:
        c.close()


def partition(c):
    assert c.native
    for group in (5, 4, 7):
        for i in range(7):
            c.kill("v" + str(i))
        c.nodes(split=group)
        if group == 5:
            c.until(lambda: c.synced(5, range(5)))
            c.tx("pause")
            c.until(lambda: c.synced(6, range(5)))
        elif group == 4:
            c.until(lambda: c.synced(6, range(4)))
            pkt = c.sign("resume")
            c.submit(pkt)
            # Loss of the relaying process after a durable outbox. The new
            # process may re-submit the same gas envelope and nothing else.
            c.kill("owner0")
            time.sleep(7)
            assert c.synced(6, range(4))
            c.log("unknown finality", revision=6)
            c.rejoin("owner0")
            c.call("owner0", "relay", 7)
            assert c.synced(6, range(4))
        else:
            c.until(lambda: c.synced(6) or c.synced(7), 140)
            c.settle(pkt)
            c.call("owner0", "relay", 7)
            c.until(lambda: c.synced(7))
            assert c.call("owner0", "observe") == c.b
            c.log("late finality", revision=c.b["rev"], outcome="one committed resume")
        c.log("partition", group=group, revision=c.b["rev"])


def conformance(c):
    # Economic demand stays separate from these explicit transition tests.
    c.kill("planner")
    c.rejoin("replacement")
    c.planner = "replacement"
    c.log("interruption before signing", revision=c.b["rev"])
    c.tx("pause")
    rejected(
        c,
        "paused",
        lambda: c.sign("bind", [[0, 0, 7, 10, 0, 6, 0, 9, 1, 0]], "ab" * 32),
    )
    c.tx("resume")
    serve(c, order(0, True), separate=True)
    assert board(c, 0.2) == ["form"] * 3
    original = c.tx("form")
    rows, art = bind(c, order(2, True), "enterprise")
    rejected(c, "premature payment", lambda: c.sign("pay", rows))
    c.kill("owner1")
    manufacture(c, rows, art)
    apply(c, rows[0], art, True)
    c.tx("pay", [rows[0]])
    assert c.b["escrow"] == 5
    c.log("independent settlement", escrow=5, unavailable="Y")
    c.rejoin("owner1")
    rejected(c, "wrong second output", lambda: c.call("owner1", "effect", rows[1], {}))
    c.tx("dispute", [rows[1]])
    c.tx("wind")
    rejected(c, "unreleased liability", lambda: c.sign("close"))
    rejected(c, "reissue material", lambda: c.sign("start", rows))
    apply(c, rows[1], art)
    c.tx("pay", [rows[1]])
    c.tx("close")
    rejected(c, "retired charter", lambda: replay(c.b, original, now(), c.net))
    rejected(
        c,
        "consumed stock",
        lambda: c.sign("bind", [[8, 0, 7, 10, 0, 6, 0, 9, 3, 0]], "ac" * 32),
    )
    assert board(c, 0.2) == ["form"] * 3
    c.tx("form")
    rejected(
        c,
        "old firm",
        lambda: c.sign("bind", [[8, 0, 7, 10, 0, 6, 0, 9, 9, 1]], "ac" * 32),
    )
    c.tx("wind")
    c.tx("close")
    rows, _ = bind(c, order(6, True), "pool", "cancel")
    c.tx("cancel", rows)
    rejected(c, "replayed cancellation", lambda: c.sign("cancel", rows))


def world(c, label):
    if label == "partition":
        return partition(c)
    if label == "conformance":
        return conformance(c)
    if label == "short":
        for demand in [
            order(0, True, local=3, overhead=6),
            order(2, True, overhead=5),
            order(4, True, overhead=6),
            order(6, value=1),
            order(7, local=4, wait=17),
        ]:
            serve(c, demand)
        serve(c, order(7, local=2))
        return
    assert label in ("continuity", "reversal")
    # The same prefix goes through a real market. The planner never receives
    # the stream, branch, future size or fault schedule.
    for demand in (
        order(0, local=2),
        order(1, partner=True, capable=False),
        order(2, True),
        order(4, True),
        order(6, True),
        order(8, True),
    ):
        serve(c, demand, loss=demand["rows"][0][0] == 8)
    for demand in (
        order(10, local=1, overhead=7),
        order(11, local=3, overhead=6),
        order(12, overhead=6),
    ):
        serve(c, demand)
    for i in (14, 16):
        serve(
            c,
            order(
                i,
                True,
                local=13 if label == "continuity" else 3,
                overhead=0.7 if label == "continuity" else 8,
            ),
        )
    if c.b["org"] and "wind" in board(c, 8):
        c.tx("wind")
        c.tx("close")
    before = c.b["rev"]
    for role in ["owner0", "owner1"]:
        c.kill(role)
        c.rejoin(role)
    assert c.call("owner0", "local", order(0)["rows"][0]) == c.local["0"]
    assert before == c.b["rev"]
    rejected(
        c,
        "local to external",
        lambda: c.call(
            "owner0", "request", [[0, 0, 7, 10, 0, 6, 0, 9, 55, 0]], 13, False
        ),
    )


if __name__ == "__main__":
    for item in sys.argv[1:]:
        run(*item.split("/"))
