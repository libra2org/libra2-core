"""Private laboratory cross-checks and event projections. All deployments are synthetic."""

import copy, sys, tempfile, json, subprocess as sp
from pathlib import Path
from network import R, V, L, EXE, sandbox, put, HERE, load, replay, audit, verify, inspect
from account import ROLE


def record(name, data):
    path = R / (name + ".json")
    if path.exists():
        assert data == load(path), name
    else:
        assert not (R / "checksums.sha256").exists()
        put(path, data)


def book(slot):
    return R / load(R / f"native-{slot}.json")["folder"]


def challenge():
    folder = book("dissolve")
    db = load(folder / "proof.json")
    es = db[0]["events"]

    def test(n, name, change, tmp):
        packet = copy.deepcopy(es[n - 1]["packet"])
        state = es[n - 2]["book"]
        stamp = es[n - 1]["time_us"]
        change(packet)
        put(tmp / "check.json", [state, packet, stamp])
        out = sp.run(
            sandbox(L / "offline.sb", EXE, "check", tmp),
            capture_output=True,
            timeout=10,
        )
        if name == "control":
            assert not out.returncode and json.loads(out.stdout) == es[n - 1]["book"]
        else:
            assert out.returncode == 1 and b"Error:" in out.stderr, (name, out.stderr)
            try:
                replay(state, packet, stamp, state["deployment"])
            except Exception as exc:
                from nacl.exceptions import BadSignatureError

                assert isinstance(
                    exc, (AssertionError, ValueError, StopIteration, BadSignatureError)
                ), repr(exc)
            else:
                raise AssertionError(name)
            rejects[name] = out.stderr.decode().splitlines()[0][:120]

    rejects = {}
    with tempfile.TemporaryDirectory(dir=V / "private") as td:
        tmp = Path(td)
        test(6, "control", lambda p: None, tmp)

        def edit(i, value):
            return lambda p: p[0].__setitem__(i, value)

        for case in [
            (3, "amend", edit(4, "amend")),
            (6, "withdrawal", edit(4, "withdraw")),
            (6, "shared administrator", edit(4, "delegate")),
            (6, "missing consent", lambda p: p[1].pop()),
            (6, "duplicate member", lambda p: p[1].__setitem__(1, p[1][0])),
            (6, "wrong genesis", edit(7, "11" * 32)),
            (6, "new deployment", edit(0, "22" * 32)),
            (6, "generation rollback", edit(2, [1] * 7)),
            (6, "expired", edit(1, 0)),
            (6, "overspend", edit(5, [[0, 18, 10, 2]])),
            (6, "price limit", edit(5, [[0, 12, 11, 2]])),
            (6, "duplicate lane", edit(5, [[0, 12, 6, 2], [1, 12, 6, 2]])),
            (7, "fabricated artifact", edit(6, "01" * 32)),
            (7, "untrusted model", edit(4, "override")),
            (11, "branch replay", edit(3, 1)),
            (11, "different supplier", edit(5, [[2, 12, 6, 3]])),
            (13, "contradiction", edit(6, "ee" * 32)),
            (14, "premature close", edit(4, "close")),
            (15, "double payment", edit(5, [[2, 12, 6, 3]] * 2)),
            (17, "replayed closure", edit(3, 17)),
            (17, "competing claimant", lambda p: p.__setitem__(2, 1)),
        ]:
            test(*case, tmp)
    for mode in ("partial", "fork", "weight", "missing"):
        p = copy.deepcopy(db)
        if mode == "partial":
            p[0]["events"].pop()
        if mode == "fork":
            p[0]["events"][3]["book"]["cash"][0] += 1
        if mode == "weight":
            p[4]["power"] = 80
        if mode == "missing":
            p.pop()
        try:
            audit(folder, p)
        except AssertionError:
            rejects[mode] = "proof replay refused"
        else:
            raise AssertionError(mode)
    split = [
        (e["group"], e["revision"])
        for e in load(book("split") / "events.json")
        if e["event"] == "partition"
    ]
    assert split == [(5, 3), (4, 3), (7, 5)]
    record(
        "invariant-results",
        dict(
            status="PASS",
            scope="Closed chain 4, 7x10 validator power. No discretionary mint, seat, treasury or charter amendment.",
            partition=[list(x) for x in split],
            rejections=rejects,
        ),
    )
    print("Rejected", len(rejects), "mutations. Quorum", split)


def finances(cash, guaranteed, obligations, commitment, net):
    # Economic stress test. Guarantees are valued at par, disputed claims at zero.
    if cash + guaranteed < obligations:
        return "INSOLVENT"
    if cash - commitment < 4:
        return "ILLIQUID"
    return "PROFITABLE" if net > 0 else "SOLVENT"


def reports():
    lifecycles = {}
    ledgers = {}
    formation = {}
    for case in ["dissolve", "renew", "residual", "suspended", "adverse", "conform"]:
        path = book(case)
        b = audit(path)
        trace = load(path / "events.json")
        es = load(path / "proof.json")[0]["events"]
        ledgers[case] = []
        for e in es:
            s = e["book"]
            pending = [j for j in s["jobs"] if j["phase"] not in ("paid", "cancelled")]
            claims = sum(j["terms"][1] for j in pending)
            promises = sum(j["terms"][2] + 2 for j in pending)
            collateral = 2 * len(pending)
            assert s["escrow"] == claims + promises + collateral
            assert sum(s["cash"]) + s["escrow"] == 300
            receivable = sum(
                j["terms"][1] for j in pending if j["phase"] == "delivered"
            )
            held = sum(
                sum(j["terms"][1:3]) + 4 for j in pending if j["phase"] == "unknown"
            )
            cash = s["cash"][7] if len(s["cash"]) > 7 else 0
            ledgers[case].append(
                dict(
                    rev=s["rev"],
                    op=e["packet"][0][4],
                    state=s["phase"],
                    cash=s["cash"],
                    escrow=s["escrow"],
                    available=max(cash - 4, 0) if s["phase"] == "ACTIVE" else 0,
                    customer=claims,
                    compensation=promises,
                    collateral=collateral,
                    receivable_in_customer=receivable,
                    quarantine_in_escrow=held,
                    revenue=s["revenue"],
                    spent=s["paid"],
                    margin=s["revenue"] - s["paid"],
                    distribution=s["distribution"],
                    order_states=[j["phase"] for j in s["jobs"]],
                )
            )
        ballots = []
        for t in trace:
            if t["event"] == "ballot":
                for k, (v, sig) in zip([1, 7, 8], t["votes"], strict=True):
                    verify(b["keys"][k], "vote", v, sig)
                    assert v["role"] == ROLE[k] and v["net"] == b["deployment"]
                    assert (
                        v["expected"] == v["gross"] - v["time_and_capital"] - v["risk"]
                    )
                    assert (v["choice"] == "accept") == (v["expected"] > v["outside"])
                ballots.append([v for v, _ in t["votes"]])
            if t["event"] == "bid":
                row = t["terms"]
                assert row[0] == b["deployment"]
                verify(b["keys"][{2: 2, 3: 10}[row[3]]], "bid", row, t["signature"])
        assert all(v["choice"] != "accept" for v in ballots[0])
        assert all(v["choice"] == "accept" for v in ballots[2])
        formation[case] = dict(
            ballots=ballots,
            options=next(t for t in trace if t["event"] == "competition"),
        )
        lifecycles[case] = dict(
            folder=path.name,
            network=b["deployment"],
            phase=b["phase"],
            rev=b["rev"],
            balances=b["cash"],
            escrow=b["escrow"],
            distributed=b["distribution"],
            milestones=[
                e
                for e in trace
                if e["event"]
                in (
                    "recovered",
                    "liquidity",
                    "denied",
                    "distribution recovered",
                    "consumer restarted",
                )
            ],
        )
    a = lifecycles["dissolve"]
    assert a["balances"] == [144, 45, 27, 21, 13, 25, 25, 0]
    assert (
        lifecycles["renew"]["phase"] == "ACTIVE"
        and lifecycles["suspended"]["escrow"] == 22
    )
    assert lifecycles["residual"]["phase"] == "DISSOLVED"
    crisis = next(e["proposal"] for e in a["milestones"] if e["event"] == "liquidity")
    tests = [
        (25, 0, 0, 9, 9),
        (crisis["available"], 12, 8, crisis["cost"], 5),
        (13, 0, 15, 0, -2),
    ]
    conditions = [finances(*x) for x in tests]
    assert conditions == ["PROFITABLE", "ILLIQUID", "INSOLVENT"]
    mandate = load(HERE.parents[1] / "genesis-v2/src/lab/enterprise.json")
    record(
        "enterprise-charter",
        dict(
            mandate=mandate,
            deployment=a["network"],
            origin=load(book("dissolve") / "deployment.json")["anchor"],
        ),
    )
    record("enterprise-lifecycle", lifecycles)
    record(
        "treasury-ledger",
        dict(
            accounts=list("ABCDEFG") + ["treasury"],
            worlds=ledgers,
            stress=dict(
                inputs=[list(t) for t in tests],
                results=conditions,
                assumptions="Cash, reliable incoming, unconditional debts, proposed cost, margin. Insolvency is a negative hypothetical balance sheet test. Fully collateralized native obligations preclude this debt.",
            ),
        ),
    )
    record("formation-report", formation)
    print(
        "Verified formation and balances",
        [(k, v["phase"], v["balances"], v["escrow"]) for k, v in lifecycles.items()],
    )


def deep():
    totals = [0, 0, 0]
    for f in sorted(R.glob("e-*/proof.json")):
        b = inspect(f.parent)
        totals[0] += 1
        totals[1] += b["rev"]
        if load(f.parent / "deployment.json")["anchor"]["chain"] == 4:
            totals[2] += 7
    print("Deep replay", totals)


if __name__ == "__main__":
    {"security": challenge, "reports": reports, "deep": deep}[sys.argv[1]]()
