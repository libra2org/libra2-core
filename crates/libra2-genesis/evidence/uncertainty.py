"""Independent fault injection outside the restricted replacement's view."""

from runtime import *
from check import FACTS

# When each source becomes reachable, whether execution made it through
# the physical write, and whether a backup can be dispatched.
FAULTS = {
    "evidence_missing": (None, False, None, False, True),
    "primary_confirmed_late": (6, True, None, False, True),
    "safe_substitution": (3, False, 3, True, True),
    "late_negative_no_dispatch": (5, False, None, False, True),
    "lost_standby_reply": (3, False, None, True, True),
    "late_standby_proof": (3, False, 5, True, True),
    "both_proved_absent": (3, False, 5, False, True),
    "standby_never_used": (3, False, 5, False, False),
}


def projection(folder):
    audit(folder)
    stream = []
    names = dict(
        handoff="B_fenced_none",
        finish_B="B_effect",
        unknown_C="C_dispatched",
        finish_C="C_effect",
        expire_cut="C_fenced_none",
    )
    for e in load(folder / "proof.json")[0]["events"]:
        b = e["book"]
        if b["tick"] < 3:
            continue
        op = e["packet"][0][4]
        if op in ("rotate", "revoke"):
            continue
        j = next(j for j in b["jobs"] if j["terms"][0] == 3)
        assert all(x["applied"] for x in b["jobs"] if x != j)
        phase = {"accepted": "closed", "unfinished": "closed", "backup": "C_ready"}.get(
            j["phase"], j["phase"]
        )
        paid = ["", "B", "C"][j["paid"]]
        bond = 6 if phase == "unknown_B" else 0
        state = dict(
            tick=b["tick"],
            phase=phase,
            cash=b["cash"],
            reserve=b["escrow"] - bond,
            bond=bond,
            accepted=paid,
            applied=int(j["applied"]),
            material=(
                "accepted"
                if paid
                else "uncertain" if phase.startswith("unknown") else "unfinished"
            ),
        )
        stream.append(dict(event=names.get(op, op) if stream else "start", state=state))
    return stream


def refused(call):
    try:
        call()
    except (AssertionError, ValueError, RuntimeError):
        return
    raise AssertionError("unexpected authorization")


def fork(case, kind):
    start, done, other, finished, dispatch = FAULTS[case]
    c = Cell("fork", kind)
    x = [0, 0, 0, 0, 0, 0, 12, 6, 1, 9]
    y = [1, 2, 31, 0, 1, 0, 12, 6, 0, 0]
    z = [3, 0, 3, 0, 2, 0, 12, 6, 1, 9]
    try:
        c.setup()
        c.tx("reserve", [x, y, z])
        c.tx("cut", [x, y, z])
        c.kill("plant")
        c.rejoin("plant")
        if done:
            c.record("finish_B", [z])
        c.kill("plant")
        c.rejoin("plant")
        c.kill("planner")
        c.kill("owner1")
        c.tx("unknown_B", [z])
        c.record("finish_B", [x, y])
        c.tx("finish_B", [x, y], payer=2)
        c.tx("apply", [x, y], payer=2)
        refused(lambda: c.sign("apply", [x, y]))
        c.tx("tick", extra="3")
        assert c.b["cash"] == [74, 118, 90] and c.b["escrow"] == 18
        c.replace()
        started = mono()
        charges = []
        budget = 12
        public = []
        for _ in range(10):
            tick = c.b["tick"]
            j = c.b["jobs"][-1]
            if j["paid"]:
                c.tx("apply", [z], payer=2)
                break
            if j["phase"] == "unfinished":
                break
            secondary = j["phase"] in ("unknown_C", "backup")
            op = "finish_C" if secondary else "finish_B"
            none = "expire_cut" if secondary else "handoff"
            available = other if secondary else start
            public.append([tick, j["phase"], c.b["cash"], c.b["escrow"], budget])
            decision = "wait"
            for step in (0, 1, 2):
                if not budget:
                    break
                if step == 2 and tick < (5 if secondary else 3):
                    continue
                action = c.call(
                    "replacement", "decision", step, len(charges), "missing", budget
                )
                if action == "wait":
                    break
                budget -= 1
                charges.append([tick, action, "unavailable"])
                if available is None or tick < available:
                    continue
                try:
                    if action == "fence":
                        c.record(none, [z])
                    target = none if action == "fence" else op
                    c.proof(target, [z])
                except (ValueError, AssertionError):
                    continue
                charges[-1][2] = target
                decision = c.call(
                    "replacement",
                    "decision",
                    step,
                    (len(charges) - 1),
                    "verified",
                    budget,
                )
                break
            put(
                c.out / "inquiries.json",
                dict(calls=charges, public=public, remaining=budget),
            )
            if decision == "settle":
                c.tx(target, [z], payer=2)
                if (
                    target == "handoff"
                    and c.b["jobs"][-1]["phase"] == "backup"
                    and dispatch
                ):
                    if finished:
                        c.record("finish_C", [z])
                    c.kill("plant")
                    c.rejoin("plant")
                    c.tx("unknown_C", [z])
                continue
            if tick >= 6:
                break
            c.tx("tick")
            if tick == 3 and done:
                c.tx("revoke", extra="1/")
        if done:
            refused(lambda: c.record("handoff", [z]))
        put(
            c.out / "elapsed.json",
            dict(ms=mono() - started, held=c.b["escrow"], units=(12 - budget) * 0.02),
        )
        c.finish()
        return c.out.name
    finally:
        c.close()


if __name__ == "__main__":
    kind = sys.argv[1]
    index = R / (kind + "-forks.json")
    entries = load(index) if index.exists() else {}
    for case in sys.argv[2:] or FAULTS:
        if case in entries:
            continue
        entries[case] = fork(case, kind)
        put(index, entries)
    if len(entries) == 8:
        result = {k: projection(R / v) for k, v in entries.items()}
        assert (
            len(
                {
                    json.dumps(load(R / v / "inquiries.json")["public"][0])
                    for v in entries.values()
                }
            )
            == 1
        )
        put(R / (kind + "-projection.json"), result)
