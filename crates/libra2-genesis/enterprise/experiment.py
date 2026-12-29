"""Synthetic opportunities on a single continuing balance sheet per world."""

from network import R, load, put, Cell, audit
import science_cash


def refuse(c, label, fn):
    try:
        fn()
    except (AssertionError, StopIteration, ValueError) as e:
        c.log("denied", scenario=label, reason=str(e)[:128], revision=c.b["rev"])
        return
    raise AssertionError(label)


def conformance(c):
    c.form()
    t = [0, 12, 6, 2]
    u = [0, 12, 6, 3]
    c.tx("reserve", [t])
    refuse(c, "overlapping pledge", lambda: c.sign("reserve", [[1, 12, 6, 2]]))
    refuse(c, "wrong consideration", lambda: c.sign("transfer", [u]))
    c.tx("transfer", [t])
    c.tx("start", [u])
    refuse(c, "late transfer", lambda: c.sign("transfer", [u]))
    c.tx("deliver", [u], c.make(u, True))
    c.kill("owner1")
    c.rejoin("owner1")
    c.tx("settle", [u])
    c.tx("resume")
    t = [1, 12, 6, 2]
    c.tx("reserve", [t])
    c.tx("cancel", [t])
    t = [2, 12, 6, 2]
    c.tx("reserve", [t])
    c.tx("wind")
    c.kill("owner2")
    for i in range(3):
        c.tx("advance")
    refuse(c, "expired transfer", lambda: c.sign("transfer", [t]))
    c.tx("expire", [t])
    c.tx("close")


def run(label, kind, operation):
    dest = R / (kind + "-" + label + ".json")
    if dest.exists():
        info = load(dest)
        assert audit(R / info["folder"]) == info["result"]
        return info
    c = Cell(label, kind)
    try:
        c.setup()
        operation(c)
        c.finish()
        summary = dict(folder=c.name, mechanism=kind, result=c.b)
        put(dest, summary)
        return summary
    finally:
        c.close()


def accounting():
    traces = {}
    for kind in ("direct", "replicated", "native"):
        result = run("conform", kind, conformance)
        events = load(R / result["folder"] / "proof.json")[0]["events"]
        phases = [e["packet"][0][4] for e in events]

        def view(n):
            return [events[n - 1]["cash"], events[n - 1]["escrow"]]

        expected = science_cash.trace(
            [
                "reserve",
                "refuse",
                "failed",
                "transfer",
                "late",
                "deliver",
                "interrupt",
                "settle",
            ]
        )
        actual = [view(i) for i in (6, 6, 6, 7, 8, 9, 9, 10)]
        assert actual == expected
        assert view(11) == view(10)
        for op, first, final in [("cancel", 12, 13), ("expire", 14, 19)]:
            start = view(first - 1)[0]
            for k, row in zip([first, final], science_cash.trace(["reserve", op])):
                assert [
                    [x + y - z for x, y, z in zip(start, row[0], science_cash.OPEN)],
                    row[1],
                ] == view(k)
        assert phases[-1] == "close" and view(20) == [
            [168, 41, 15, 21, 13, 21, 21, 0],
            0,
        ]
        traces[kind] = dict(
            folder=result["folder"],
            postings=[view(i) for i in range(5, 21)],
            operations=phases[4:],
        )
    assert (
        traces["direct"]["postings"]
        == traces["replicated"]["postings"]
        == traces["native"]["postings"]
    )
    obj = dict(
        status="PASS",
        premium_vested=1,
        replacement_quote=3,
        reclaimed=0,
        compensation=6,
        discrepancies=[],
        traces=traces,
    )
    file = R / "economic-reconciliation.json"
    if file.exists():
        assert load(file) == obj
    else:
        put(file, obj)


if __name__ == "__main__":
    accounting()
