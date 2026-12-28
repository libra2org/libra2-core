"""Fault injection never supplies missing authority. A worker verifies every step."""

from runtime import Cell, load, put, inspect, V, R, mono, now, EXE, sandbox, L
import json, sys, subprocess as sp
from copy import deepcopy


def denied(c, reason, f):
    try:
        f()
    except (ValueError, AssertionError, StopIteration) as exc:
        c.log("refused", reason=reason, exception=str(exc)[:140])
    else:
        raise AssertionError("accepted " + reason)


def term(i, lane, price=9, start=0):
    return [i, 0, i, 0, lane, start, 12, 6, int(price > 0), price]


def finish(c, rows, n=1):
    op = "finish_C" if n == 2 else "finish_B"
    c.queue("deliver start effect complete observe ack", rows, n)
    c.record(op, rows)
    c.tx(op, rows)
    c.tx("apply", rows)


def swap(c, changes):
    rows = []
    update = []
    for t, dest, price in changes:
        j = next(j for j in c.b["jobs"] if j["terms"] == t)
        rows.append(t)
        update.append([j["right"], j["supplier"], dest, price])
    return rows, json.dumps(update, separators=(",", ":"))


def native_denied(c, pkt, label):
    folder = c.d / "negative"
    folder.mkdir(exist_ok=True)
    put(folder / "check.json", [c.b, pkt, now()])
    result = sp.run(
        sandbox(L / "offline.sb", EXE, "check", folder), capture_output=True
    )
    assert result.returncode and b"Error:" in result.stderr
    c.log("rejected", reason=label, error=result.stderr.decode()[-110:])


def market(c):
    c.setup("live")
    r = [term(i, i + 16 * (i // 2)) for i in range(4)]
    c.tx("reserve", r)
    denied(c, "full calendar", lambda: c.sign("swap", *swap(c, [(r[0], 3, 8)])))
    legs = swap(c, [(r[0], 3, 8), (r[2], 2, 9)])
    cmd, sigs = c.sign("swap", *legs)
    native_denied(c, [cmd, sigs[:-1], 0], "missing incoming owner")
    native_denied(c, [cmd, sigs[::-1], 0], "wrong signers")
    denied(c, "racing sale", lambda: c.sign("swap", *swap(c, [(r[0], 4, 7)])))
    c.tx("swap", *legs)
    native_denied(c, [cmd, sigs, 0], "stale sale")
    c.tx("cancel", [r[3]])
    c.tx("cut", r[:3])
    c.tx("swap", *swap(c, [(r[0], 4, 7)]))
    finish(c, [r[1]])
    c.tx("tick", extra="3")
    remaining = [r[0], r[2]]
    c.queue("fence", remaining)
    c.record("handoff", remaining)
    c.tx("handoff", remaining)
    denied(
        c,
        "no transfer after exercise",
        lambda: c.sign("swap", *swap(c, [(r[0], 3, 8)])),
    )
    finish(c, remaining, 2)
    assert [j["paid"] for j in c.b["jobs"]] == [4, 1, 2, 0]
    c.finish()


def negotiate(c, t):
    bids = []
    for supplier in ("owner3", "owner4"):
        for bid in (None, 0, 2):
            quote = c.call(supplier, "capacity", t, bid)
            c.log("offer", supplier=supplier, quote=quote)
        price = quote[0][6]
        assert quote[0][5] == "counter"
        accepted = c.call(supplier, "capacity", t, price)
        assert accepted[0][5] == "accept"
        c.log("offer", supplier=supplier, quote=accepted)
        bids.append(accepted)
    return bids


def vanish(c, uncertain):
    c.setup("live")
    x = term(0, 64)
    y = term(1, 1, 0)
    # A second C commitment has no release clause. Neither death nor a
    # replacement planner can manufacture C's signature.
    z = term(2, 2)
    c.tx("reserve", [x, y, z])
    old = c.b
    c.tx("cut", [x, y, z])
    c.queue("deliver", [x])
    if uncertain:
        c.queue("start", [x])
    for role in ("planner", "owner1", "owner2"):
        c.kill(role)
    c.tx("unknown_B", [x])
    c.tx("tick", extra="2")
    c.replace(old)
    assert not (c.d / "replacement" / "keys").exists()
    denied(
        c,
        "planner has no signing capability",
        lambda: c.call("replacement", "consent", [], 0, None),
    )
    finish(c, [y])
    c.tx("tick")
    # Partial negotiation is lost. Reconstruct from authenticated evidence.
    c.call("owner3", "capacity", x, 2)
    c.kill("replacement")
    c.replace()
    assert not (c.d / "replacement" / "keys").exists()
    for t in [z, x]:
        bids = negotiate(c, t)
        evidence = "absent"
        try:
            c.queue("fence", [t])
            c.record("rescue", [t])
        except ValueError:
            assert uncertain and t == x
            evidence = "started"
        p = c.call("replacement", "branch", t, bids, evidence)
        c.log("decision", proposal=p)
        choice = c.call("owner0", "select", t, bids, evidence, p)
        if t == z:
            assert choice == "hold"
            denied(c, "C did not consent to a release", lambda: c.sign("rescue", [z]))
            continue
        if uncertain:
            assert choice == "hold"
            denied(
                c, "in-flight work disables absence", lambda: c.record("rescue", [x])
            )
            denied(c, "no signed release", lambda: c.sign("rescue", [x]))
            continue
        assert choice == "rescue"
        c.tx(choice, [x])
        denied(c, "delayed original command", lambda: c.queue("deliver", [x]))
        c.queue("deliver start effect", [x], 2)
        c.kill("plant")
        c.rejoin("plant")
        c.queue("effect complete observe", [x], 2)
        c.record("finish_C", [x])
        c.kill("custody")
        c.rejoin("custody")
        c.tx("finish_C", [x])
        c.queue("ack", [x], 2)
        c.sign("apply", [x])
        c.kill("consumer")
        c.rejoin("consumer")
        c.tx("apply", [x])
        denied(c, "duplicate application", lambda: c.tx("apply", [x]))
        denied(c, "duplicate settlement", lambda: c.tx("finish_C", [x]))
    c.tx("tick", extra="2")
    c.tx("handoff", [z])
    for role in ("owner1", "owner2"):
        c.rejoin(role)
    denied(
        c,
        "stale supplier approval",
        lambda: c.call(
            "owner1",
            "consent",
            ["", 0, [], 0, "cut", [x], "", old["rev"]],
            old["rev"],
            None,
        ),
    )
    denied(c, "late original result", lambda: c.record("finish_B", [x]))
    expected = (
        ([217, 42, 17, 18, 6], 0) if not uncertain else ([214, 36, 17, 10, 5], 18)
    )
    assert (c.b["cash"], c.b["escrow"]) == expected, (c.b["cash"], c.b["escrow"])
    c.finish()


def delayed(c):
    c.setup("live")
    x, y = term(0, 0), term(1, 1)
    c.tx("commission", [x, y])
    c.queue("deliver start effect", [x])
    c.kill("plant")
    c.rejoin("plant")
    c.queue("complete observe", [x])
    c.tx("tick")
    for _ in range(1):
        new = c.call("owner1", "new")
        c.tx("rotate", extra="1/" + new)
    denied(c, "retired generation", lambda: c.queue("deliver", [y]))
    c.tx("tick", extra="3")
    c.tx("tick")
    c.record("finish_B", [x])
    denied(c, "contradictory drain", lambda: c.queue("fence", [x]))
    c.tx("finish_B", [x])
    c.tx("apply", [x])
    c.queue("fence", [y])
    c.record("handoff", [y])
    c.tx("handoff", [y])
    c.finish()


def run(label, kind="native"):
    c = Cell(label, kind)
    try:
        if label == "exchange":
            market(c)
        elif label == "delayed":
            delayed(c)
        elif label == "smoke":
            c.setup("live")
            t = term(0, 0)
            c.tx("commission", [t])
            finish(c, [t])
            c.finish()
        else:
            vanish(c, label == "uncertain")
        summary = dict(
            folder=c.name,
            balances=c.b["cash"],
            escrow=c.b["escrow"],
            revisions=c.b["rev"],
            applied=sum(j["applied"] for j in c.b["jobs"]),
            mechanism=kind,
        )
        put(c.out / "result.json", summary)
        return summary
    finally:
        c.close()


if __name__ == "__main__":
    name = sys.argv[1]
    kind = sys.argv[2] if len(sys.argv) > 2 else "native"
    labels = {
        "vanish": ["success", "uncertain"],
        "recovery": ["success", "uncertain", "delayed"],
    }.get(name, [name])
    for label in labels:
        path = R / (kind + "-" + label + ".json")
        if not path.exists():
            put(path, run(label, kind))
        else:
            inspect(R / load(path)["folder"])
        print(load(path), flush=True)
