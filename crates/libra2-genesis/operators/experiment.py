"""Live milestones and operator disappearance. No reference states in this process."""

from runtime import *

CASES = dict(
    primary="reserve cut finish_B apply",
    voluntary_exit="reserve cut signed_exit_B finish_C apply",
    silent_primary="reserve cut tick tick tick handoff finish_C apply",
    both_silent="reserve cut tick tick tick handoff tick tick expire_cut",
    uncut="reserve tick tick expire_uncut",
    exit_then_standby_silent="reserve cut signed_exit_B tick tick tick tick tick expire_cut",
)


def term(i=0, lane=0, start=0):
    return [i, 0, i, 0, lane, start, 12, 6, 1, 9]


def project(out):
    rows = []
    for e in load(out / "proof.json")[0]["events"][1:]:
        cmd = e["packet"][0]
        b = e["book"]
        j = b["jobs"][0]
        phase = j["phase"]
        paid = j["paid"]
        rows.append(
            dict(
                action=cmd[4],
                after=dict(
                    phase=phase if b["escrow"] else "closed",
                    tick=b["tick"],
                    cash=b["cash"],
                    price_hold=12 if b["escrow"] else 0,
                    bond=b["escrow"] - 12 if b["escrow"] else 0,
                    stock=int(phase in ("reserved", "uncut")),
                    unfinished=int(phase in ("primary", "backup", "unfinished")),
                    accepted=int(paid != 0),
                    payee=["", "B", "C"][paid],
                    exit_paid=6 * int(j["penalized"]),
                    applied=int(j["applied"]),
                ),
            )
        )
    return rows


def attempt(case, kind="native"):
    c = Cell(case, kind)
    try:
        c.setup()
        t = term()
        for op in CASES[case].split():
            c.tx(op, [] if op == "tick" else [t])
            if op == "reserve" and case == "uncut":
                c.replace()
                c.kill("owner0")
                c.kill("owner1")
            if op == "cut" and case in ("silent_primary", "both_silent"):
                c.kill("planner")
                c.kill("owner1")
                if case == "silent_primary":
                    assert c.replace({"rev": 1})[0][1] == "primary"
                else:
                    c.kill("owner0")
            if op == "handoff" and case == "silent_primary":
                c.worker("owner1")
                try:
                    c.sign("finish_B", [t])
                except ValueError as exc:
                    c.log("late_return_denied", reason=str(exc))
                else:
                    raise AssertionError("obsolete owner")
            if op == "finish_B":
                assert c.replace()[0][1] == "accepted"
        c.finish()
        return c.out
    finally:
        c.close()


if __name__ == "__main__":
    for name in sys.argv[1:]:
        if name == "fixtures":
            rows = {}
            for n in CASES:
                cached = sorted(
                    f
                    for f in R.glob("op-" + n + "-*/proof.json")
                    if load(f.parent / "deployment.json")["anchor"]["chain"] == 4
                )
                if cached:
                    folder = cached[-1].parent
                    inspect(folder)
                else:
                    folder = attempt(n)
                rows[n] = project(folder)
            put(R / "projection.json", rows)
        else:
            attempt(name)
