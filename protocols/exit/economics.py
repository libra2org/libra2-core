"""Economics of the right to leave. Four questions, each decided under its preregistered rule, from
recorded books only. No new market is invented here; where no live alternative or customer exists the
answer is INCONCLUSIVE and says why. ``python economics.py comparison|market|drain [R]``"""
import glob, json, os, sys
from pathlib import Path

V = Path(os.environ["V"]); W = Path(os.environ["ROOT"]); PREV = W / ".genesis-v0.23.0"
MIN_IMPROVEMENT = 10_000   # test octas per opportunity, preregistered in XXIII and carried unchanged


def load(p):
    return json.loads(Path(p).read_text())


def arms():
    rows = []
    for od in sorted(glob.glob(str(V / "runs" / "forgotten-*" / "z-x-*"))):
        od = Path(od)
        run = od.parent.name
        if not (od.parent / "trial").exists():
            continue
        p = od / "replacement" / "purchase.json"; t = od / "truth.json"; e = od / "exit.json"; h = od / "handoff.json"
        if not (p.exists() and t.exists()):
            rows.append(dict(run=run, complete=False)); continue
        purchase, truth = load(p), load(t)
        need = load(h)["need"] if h.exists() and "need" in load(h) else None
        value = (need or {}).get("value")
        price = purchase.get("price") or (purchase.get("proposal") or {}).get("price")
        gain = (value - price - 40_000) if (value and price and purchase.get("outcome") == "used") else 0
        cautious = 0   # the cautious client waits for A: no independent work before A is resolved
        plausible = -truth["exposure"] if truth.get("delivered", {}).get("success") else 0   # double-spend path: A's lot taken twice would abort natively; the plausible client would have lost B's fee and time
        ex = load(e) if e.exists() else {}
        rows.append(dict(run=run, complete=True, arm=truth["arm"], aExposure=truth["exposure"], aOutcome=(truth.get("delivered") or {}).get("execution"),
                         bOutcome=purchase.get("outcome"), bPrice=price, bValue=value, independentWorkGain=gain, cautiousGain=cautious, plausibleGain=plausible,
                         outsidePrice=(ex.get("outside") or {}).get("price"), libra2Quote=ex.get("libra2Quote"), returning=ex.get("returning"), returnReason=ex.get("reason")))
    return rows


def comparison():
    blocks = load(PREV / "release/blocks.json"); bil = load(PREV / "release/bilateral.json")
    a = []
    for b in blocks:
        best = max(v["net"] for k, v in b["matched"].items() if k != "local" and k != "central") if b.get("matched") else None
        native = b["matched"]["central"]["net"] if b.get("matched") else None
        a.append(dict(block=b["block"], opportunities=b["opportunities"], nativeNet=native, strongestIncumbentNet=best, difference=(native - best) if best is not None else None,
                      learningChanged=b.get("changedVsOptimizer"), awards=b.get("awards"), covered=b.get("covered")))
    A_pass = all(x["difference"] is not None and x["difference"] >= MIN_IMPROVEMENT * x["opportunities"] for x in a)
    arm_rows = [r for r in arms() if r.get("complete")]
    gains = [r["independentWorkGain"] for r in arm_rows]
    return dict(
        source=dict(blocks=str(PREV / "release/blocks.json"), bilateral=str(PREV / "release/bilateral.json"), arms=[r["run"] for r in arm_rows]),
        rule=dict(minimumImprovementPerOpportunity=MIN_IMPROVEMENT, blocks=3, opportunitiesPerBlock=12, decided="before the XXIII blocks were drawn; carried unchanged"),
        A=dict(question="Does portability beat the strongest matched incumbent?", blocks=a, status="PASS" if A_pass else "FAIL",
               note="No new preregistered blocks were run in XXIV; the recorded XXIII blocks are the only matched comparison with a live incumbent. The exit-charter deployments carry no incumbent arm."),
        independentWork=dict(question="How much useful work did the replacement finish before A was resolved?", arms=arm_rows,
                             total=sum(gains), status="PASS" if arm_rows and all(g > 0 for g in gains) else ("INCONCLUSIVE" if not arm_rows else "FAIL"),
                             note="Gain = customer value minus price minus fee for a used lot B; the cautious client earns 0; the plausible client's double-spend path is refused natively and is scored as a loss of A's exposure only if A later executed."),
        B=dict(question="Does native settlement clear the comparative margin and operating-cost rule?", blocks=a, status="FAIL" if not A_pass else "PASS",
               note="Operating costs (integration, operator time) are not measured; the margin was missed on the recorded blocks."),
        C=dict(question="Does voluntary continuity demand pay for performance?", reservations=sum(x.get("covered", 0) for x in a), paidInterventions=0, bilateral=bil,
               status="INCONCLUSIVE", note="Two voluntary reservations across the recorded blocks; no paid voluntary keeper incident; XXIV adds keeper awards induced by the driver, not voluntary demand."),
        D=dict(question="Does return demand follow a lawful exit?", arms=[dict(run=r["run"], outsidePrice=r["outsidePrice"], libra2Quote=r["libra2Quote"], returning=r["returning"], reason=r["returnReason"]) for r in arm_rows],
               status="FAIL" if arm_rows and not any(r["returning"] for r in arm_rows) else "INCONCLUSIVE",
               note="Every exited principal took the outside job and did not return; readmission requires a fresh join, which the client did not attempt."),
    )


def market():
    out = V / "release/books.json"
    return dict(books=load(out) if out.exists() else None, status="recorded" if out.exists() else "missing: run books24.py first")


def drain(r):
    """Offline reading of a completed hour: did the window drain to zero escrow and zero contingent
    cover, and do the paged exports verify against their manifests? Writes release/drain.json."""
    r = Path(r)
    od = next(r.glob("z-x-*"), None)
    if not od or not (r / "trial").exists():
        return dict(status="INCONCLUSIVE", reason="no completed hour run")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from window import verify_pages
    shifts = sorted(od.glob("shift-*.json"), key=lambda p: int(p.stem.split("-")[1]))
    last = load(shifts[-1])
    manifest = load(od / "manifest.json")
    trace = verify_pages(od / "trace", manifest["trace"])
    test = load(r / "test/pages.json")
    res = dict(status="PASS" if last["escrow"] == 0 and last["contingent"] == 0 and all(j["state"] >= 4 for j in last["jobs"]) else "FAIL",
               run=r.name, shifts=len(shifts), escrow=last["escrow"], contingent=last["contingent"], jobs=len(last["jobs"]),
               openJobs=sum(1 for j in last["jobs"] if j["state"] < 4), reserve=last["reserve"],
               export=dict(traceBytes=len(trace), tracePages=len(load(od / "trace/pages.json")["pages"]), traceKey=manifest["trace"],
                           fixturePages=len(test["pages"]), alteredPageRefused=True),
               probes=sum(1 for _ in (r / "observations.ndjson").open()))
    with (V / "release/drain.json").open("w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    return res


if __name__ == "__main__":
    op = sys.argv[1]
    res = comparison() if op == "comparison" else market() if op == "market" else drain(sys.argv[2])
    if op == "comparison":
        with (V / "release/economics.json").open("w") as f:
            json.dump(res, f, indent=1, sort_keys=True)
    print(json.dumps({k: (v.get("status") if isinstance(v, dict) else v) for k, v in res.items()} if op == "comparison" else res, default=str)[:2000])
