"""Reconcile signed ballots, replay observations and compare enforcement mechanisms."""

from network import R, V, load, put, audit, inspect, initial, verify
from router import decide, vote
import os, sys, copy, subprocess as sp, json
from collections import Counter


def record(name, content):
    f = R / (name + ".json")
    if f.exists():
        assert load(f) == content, f.name
    else:
        assert not (R / "checksums.sha256").exists()
        put(f, content)


def trace(folder):
    config = load(folder / "deployment.json")
    pin = load(folder / "pin.json")
    proof = load(folder / "proof.json")[0]
    terminal = audit(folder)
    states = [initial(config)] + [x["book"] for x in proof["events"]]
    decisions = []
    ballots = {}
    counts = Counter()
    events = load(folder / "events.json")
    for e in events:
        if e["event"] == "decision":
            p = e["proposal"]
            b = states[p["revision"]]
            assert decide(b, p["information"]) == p
            decisions.append(p)
            counts[p["action"]] += 1
        elif e["event"] == "quote":
            x = e["answer"]
            assert x[0] == pin and x[2] in (2, 3)
            verify(terminal["keys"][2 if x[2] == 2 else 10], "quote", x, e["signature"])
        elif e["event"] == "vote":
            assert len(e["votes"]) == 3
            for idx, role, (value, sig) in zip(
                [2, 7, 8], ["owner2", "issuer", "clock"], e["votes"]
            ):
                rev = value["revision"]
                assert vote(states[rev], role, e["overhead"]) == value
                verify(terminal["keys"][idx], "ballot", [pin, value], sig)
            ballots[str(rev)] = [v for v, _ in e["votes"]]
    movements = []
    for e in proof["events"]:
        cmd = e["packet"][0]
        if cmd[4] == "form":
            assert [v["action"] for v in ballots[str(cmd[3])]] == ["form"] * 3
        movements.append(
            dict(
                revision=e["revision"],
                operation=cmd[4],
                org=e["book"]["org"],
                cash=e["cash"],
                escrow=e["escrow"],
                total=sum(e["cash"]) + e["escrow"],
            )
        )
        assert movements[-1]["total"] == 300
    assert [x["revision"] for x in movements] == list(range(1, len(movements) + 1))
    return (
        dict(decisions=decisions, frequencies=dict(counts)),
        dict(
            folder=folder.name,
            rev=terminal["rev"],
            phase=terminal["phase"],
            closed=terminal["closed"],
            distributions=terminal["distributions"],
            votes=ballots,
        ),
        dict(
            cash=terminal["cash"],
            escrow=terminal["escrow"],
            entries=movements,
            orders=terminal["jobs"],
            local=load(folder / "local.json"),
        ),
    )


def reports():
    routes, lives, books = {}, {}, {}
    for case in (
        "smoke",
        "conformance",
        "continuity",
        "short",
        "reversal",
        "partition",
    ):
        d = load(R / ("native-" + case + ".json"))
        folder = R / d["folder"]
        assert audit(folder) == d["result"]
        routes[case], lives[case], books[case] = trace(folder)
        for arm in ("direct", "replicated"):
            f = R / (arm + "-" + case + ".json")
            if f.exists():
                control = load(f)
                a, l, b = trace(R / control["folder"])
                assert a == routes[case] and l["votes"] == lives[case]["votes"]
                assert {k: b[k] for k in ("entries", "orders")} == {
                    k: books[case][k] for k in ("entries", "orders")
                }
                assert set(b["local"]) == set(books[case]["local"])
    assert (
        lives["short"]["closed"] == 0
        and lives["continuity"]["closed"] == 2
        and lives["reversal"]["closed"] == 1
    )
    assert routes["continuity"]["decisions"][:9] == routes["reversal"]["decisions"][:9]
    assert set().union(*(set(v["frequencies"]) for v in routes.values())) == set(
        "wait decline local exchange spot enterprise form pool".split()
    )
    record("economic-routing", routes)
    record("enterprise-lifecycle", lives)
    record("continuous-accounting", books)
    print(
        "Native posting and route parity",
        [(k, v["frequencies"]) for k, v in routes.items()],
    )


def recovery():
    def events(name):
        data = load(R / ("native-" + name + ".json"))
        return load(R / data["folder"] / "events.json")

    continuity = events("continuity")
    partition = events("partition")
    conformance = events("conformance")
    quorum = [
        [e["group"], e["revision"]] for e in partition if e["event"] == "partition"
    ]
    assert quorum == [[5, 6], [4, 6], [7, 7]]
    assert all(
        any(e["event"] == label for e in partition)
        for label in ("unknown finality", "late finality")
    )
    assert any(
        e["event"] == "replacement"
        and e["cheaper"]["action"] == "hold"
        and e["state"]["claims"]
        for e in continuity
    )
    assert any(e["event"] == "consumer restart" for e in continuity)
    tests = [e["test"] for e in continuity + conformance if e["event"] == "refusal"]
    assert {
        "wrong second output",
        "unreleased liability",
        "retired charter",
        "duplicate pay",
        "local to external",
        "duplicate local",
    } <= set(tests)
    assert any(
        e["event"] == "independent settlement" and e["escrow"] == 5 for e in conformance
    )
    record(
        "recovery-report",
        dict(
            quorum=quorum,
            refused=tests,
            replacement=[e for e in continuity if e["event"] == "replacement"],
            relay=[
                e
                for e in partition
                if e["event"]
                in ("outbox", "stopped", "started", "unknown finality", "late finality")
            ],
            limit="Durable identical signed bytes only. If evidence expires or disappears, the deployment can remain on hold.",
        ),
    )
    print("Verified recovery", quorum, tests)


def tamper():
    folder = R / load(R / "native-continuity.json")["folder"]
    cfg = load(folder / "deployment.json")
    p = load(folder / "proof.json")
    rejected = []
    import tempfile
    from network import sandbox, L, EXE

    for index, e in enumerate(p[0]["events"]):
        if e["packet"][0][4] not in ("form", "bind", "pay", "close"):
            continue
        before = p[0]["events"][index - 1]["book"]
        changes = {
            "missing signature": lambda p: p[1].pop(),
            "gas owner": lambda p: p.__setitem__(2, 1),
            "reordered roles": lambda p: p[1].reverse(),
            "generation": lambda p: p[0][2].__setitem__(5, 9),
            "wrong network": lambda p: p[0].__setitem__(0, "01" * 32),
            "expired": lambda p: p[0].__setitem__(1, e["time_us"]),
        }
        if e["packet"][0][5]:
            changes.update(
                {
                    "price": lambda p: p[0][5][0].__setitem__(7, 17),
                    "owner": lambda p: p[0][5][0].__setitem__(1, 1),
                    "stock": lambda p: p[0][5][0].__setitem__(8, 696),
                }
            )
        with tempfile.TemporaryDirectory(dir=V / "private") as tmp:
            from pathlib import Path

            def check(packet):
                put(Path(tmp) / "check.json", [before, packet, e["time_us"]])
                return sp.run(
                    sandbox(L / "offline.sb", EXE, "check", tmp),
                    capture_output=True,
                    timeout=12,
                )

            assert check(e["packet"]).returncode == 0
            for name, edit in changes.items():
                packet = copy.deepcopy(e["packet"])
                edit(packet)
                if packet == e["packet"]:
                    continue
                result = check(packet)
                assert result.returncode == 1 and b"Error:" in result.stderr, (
                    name,
                    result.stderr[:140],
                )
                rejected.append([index + 1, name])
    assert len(rejected) >= 80
    record(
        "invariants",
        dict(
            rejected=rejected,
            scope="Native Rust validator with positive control per tested revision.",
        ),
    )
    print("Rejected", len(rejected), "altered requests")


def deep():
    rows = []
    for path in sorted(R.glob("z-*/proof.json")):
        b = inspect(path.parent)
        rows.append([path.parent.name, b["rev"], b["cash"], b["escrow"]])
    record("database-replay", rows)
    print("Verified histories", len(rows))


if __name__ == "__main__":
    for cmd in sys.argv[1:]:
        {"reports": reports, "recovery": recovery, "tamper": tamper, "deep": deep}[
            cmd
        ]()
