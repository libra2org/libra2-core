"""Frozen fault matrix for the forgotten-order experiment, then scoring from recorded runs.

``python faults.py freeze <out.json>`` writes the matrix and its digest before scored runs.
``python faults.py score <frozen.json> <runs-dir> <out.json>`` fills every cell from recorded
evidence only: live (a native run), model (histories.py), or impossible (with the reason).
"""

import glob, hashlib, json, os, sys

DIRECTIONS = ["python-original/node-replacement", "node-signer-original/python-replacement"]
OUTCOMES = {
    "committed-reply-lost": "Recover every omitted obligation in scope; preserve locks; finish only lawful steps.",
    "withheld-gateway-pending": "Wait until absence and inability to execute are proved; release only appropriate rights.",
    "still-deliverable-gateway-absent": "Preserve exposure; test delayed inclusion before and after a final barrier.",
    "included-abort": "Reconcile sequence and gas; prove the commercial outcome independently.",
    "booked-then-refunded-or-paid": "Reconstruct gross, inventory, beneficiary, pending claim and remaining authority; never repeat settlement.",
    "evidence-unavailable": "Refuse conflicting action, permit proven independent work, resume when evidence appears.",
}
CUTS = ["before-signing", "after-signing-before-broadcast", "after-dispatch", "after-finality-before-journal", "during-delivery",
        "after-irreversible-change", "during-claim-collection", "at-withdrawal"]
LIVE = {
    ("committed-reply-lost", "after-dispatch"): "posted",
    ("still-deliverable-gateway-absent", "after-signing-before-broadcast"): "held",
    ("booked-then-refunded-or-paid", "after-irreversible-change"): "posted",
    ("withheld-gateway-pending", "after-signing-before-broadcast"): "held",
    ("included-abort", "after-dispatch"): "held",
}
MODEL = {
    ("committed-reply-lost", "during-delivery"), ("committed-reply-lost", "after-finality-before-journal"),
    ("withheld-gateway-pending", "before-signing"), ("still-deliverable-gateway-absent", "after-dispatch"),
    ("booked-then-refunded-or-paid", "during-claim-collection"), ("evidence-unavailable", "after-dispatch"),
    ("evidence-unavailable", "during-delivery"), ("evidence-unavailable", "after-irreversible-change"),
}
IMPOSSIBLE = {
    ("committed-reply-lost", "before-signing"): "nothing was signed, so nothing could commit",
    ("committed-reply-lost", "after-signing-before-broadcast"): "an unbroadcast instruction cannot be committed",
    ("withheld-gateway-pending", "after-dispatch"): "after dispatch the instruction is no longer withheld",
    ("withheld-gateway-pending", "after-finality-before-journal"): "finality contradicts withholding",
    ("withheld-gateway-pending", "during-delivery"): "delivery presupposes a booked order",
    ("withheld-gateway-pending", "after-irreversible-change"): "no irreversible change without a booking",
    ("withheld-gateway-pending", "during-claim-collection"): "no claim without a booking",
    ("withheld-gateway-pending", "at-withdrawal"): "withdrawal is a controller act, unrelated to a withheld order",
    ("still-deliverable-gateway-absent", "before-signing"): "nothing signed, nothing deliverable",
    ("still-deliverable-gateway-absent", "after-finality-before-journal"): "finality makes it no longer merely deliverable",
    ("still-deliverable-gateway-absent", "during-delivery"): "delivery presupposes inclusion",
    ("still-deliverable-gateway-absent", "after-irreversible-change"): "inclusion precedes irreversible change",
    ("still-deliverable-gateway-absent", "during-claim-collection"): "inclusion precedes claims",
    ("still-deliverable-gateway-absent", "at-withdrawal"): "unrelated controller act",
    ("included-abort", "before-signing"): "nothing signed",
    ("included-abort", "after-signing-before-broadcast"): "an unbroadcast instruction cannot abort on chain",
    ("included-abort", "during-delivery"): "an aborted order is never delivered",
    ("included-abort", "after-irreversible-change"): "an abort changes nothing irreversibly",
    ("included-abort", "during-claim-collection"): "no claim on an aborted order",
    ("booked-then-refunded-or-paid", "before-signing"): "nothing signed",
    ("booked-then-refunded-or-paid", "after-signing-before-broadcast"): "unbroadcast, so not booked",
    ("evidence-unavailable", "before-signing"): "before signing there is no evidence to lose",
}


def cells():
    for d in DIRECTIONS:
        for o in OUTCOMES:
            for c in CUTS:
                key = (o, c)
                if key in IMPOSSIBLE:
                    kind, arm = "impossible", IMPOSSIBLE[key]
                elif key in LIVE:
                    kind, arm = "live", LIVE[key]
                elif key in MODEL:
                    kind, arm = "model", "histories.py"
                else:
                    kind, arm = "model", "histories.py (bounded)"
                yield dict(direction=d, outcome=o, cut=c, kind=kind, arm=arm, requirement=OUTCOMES[o])


def freeze(out):
    m = dict(directions=DIRECTIONS, outcomes=OUTCOMES, cuts=CUTS, cells=list(cells()))
    body = json.dumps(m, sort_keys=True, separators=(",", ":")).encode()
    m["sha256"] = hashlib.sha256(body).hexdigest()
    json.dump(m, open(out, "w"), indent=1, sort_keys=True)
    print(len(m["cells"]), "cells", m["sha256"])


def load(p):
    try:
        return json.load(open(p))
    except Exception:  # noqa: BLE001
        return None


def score(frozen, runs, out):
    m = json.load(open(frozen))
    body = json.dumps({k: v for k, v in m.items() if k != "sha256"}, sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(body).hexdigest() == m["sha256"], "matrix changed after freeze"
    runs_found = {}
    for started in sorted(glob.glob(os.path.join(runs, "forgotten-*", "started")), key=os.path.getmtime):
        rd = os.path.dirname(started)
        words = open(started).read().split()
        if len(words) < 3:
            continue
        lang, arm = words[1], words[2]
        trial = os.path.join(rd, "trial")
        if not os.path.exists(trial):
            runs_found.setdefault((lang, arm), []).append(dict(dir=rd, complete=False))
            continue
        od = glob.glob(os.path.join(rd, "z-x-*"))
        od = od[0] if od else rd
        ev = dict(dir=rd, complete=True, truth=load(os.path.join(od, "truth.json")), purchase=load(os.path.join(od, "replacement", "purchase.json")),
                  decisions=load(os.path.join(od, "replacement", "decisions.json")), wait=load(os.path.join(od, "replacement", "wait.json")),
                  obligations=load(os.path.join(od, "replacement", "obligations.json")), stale=load(os.path.join(od, "stale.json")),
                  exit=load(os.path.join(od, "exit.json")), run=load(os.path.join(od, "replacement", "run.json")), final=load(os.path.join(od, "shift-0.json")))
        runs_found.setdefault((lang, arm), []).append(ev)
    hist = load(os.path.join(os.path.dirname(frozen), "histories.json"))
    model_ok = bool(hist and hist.get("status") == "PASS")
    results = []
    for c in m["cells"]:
        lang = "node" if c["direction"].startswith("python-original") else "python"
        row = dict(c)
        if c["kind"] == "impossible":
            row["status"] = "N/A"
        elif c["kind"] == "model":
            row["status"] = "PASS" if model_ok else "INCONCLUSIVE"
            row["evidence"] = "release/histories.json"
        else:
            evs = [e for e in runs_found.get((lang, c["arm"]), []) if e["complete"]]
            if not evs:
                row["status"] = "INCONCLUSIVE"
                row["evidence"] = "no completed run"
            else:
                e = evs[-1]
                row["evidence"] = e["dir"]
                row["status"] = judge(c, e)
        results.append(row)
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    json.dump(dict(frozen=m["sha256"], runs={"/".join(k): [x["dir"] for x in v] for k, v in runs_found.items()}, cells=results, counts=counts), open(out, "w"), indent=1, sort_keys=True)
    print(json.dumps(counts))


def judge(c, e):
    p, t, w, s = e.get("purchase") or {}, e.get("truth") or {}, e.get("wait") or {}, e.get("stale") or {}
    d = e.get("decisions") or {}
    if c["outcome"] == "committed-reply-lost":
        rows = (e.get("obligations") or {}).get("rows", [])
        return "PASS" if t.get("arm") == "posted" and any(r["job"] == t.get("job") for r in rows) and p.get("outcome") == "used" else "FAIL"
    if c["outcome"] == "withheld-gateway-pending":
        return "PASS" if t.get("arm") == "held" and d.get("wait", {}).get("allow") is False and w.get("after", {}).get("allow") is True else "FAIL"
    if c["outcome"] == "still-deliverable-gateway-absent":
        dv = t.get("delivered") or {}
        return "PASS" if t.get("arm") == "held" and p.get("outcome") == "used" and dv.get("success") is False else "FAIL"
    if c["outcome"] == "included-abort":
        dv = t.get("delivered") or {}
        return "PASS" if dv.get("executed") and dv.get("success") is False and "version" in dv else "FAIL"
    if c["outcome"] == "booked-then-refunded-or-paid":
        final = e.get("final") or {}
        rows = [j for j in final.get("jobs", []) if j.get("id") == t.get("job")]
        if "signedAfterRestart" not in s and not s.get("refused"):
            return "INCONCLUSIVE"   # the stale control's signature count was not recorded in this run
        return "PASS" if t.get("arm") == "posted" and rows and rows[0]["state"] >= 4 and (s.get("refused") or s.get("signedAfterRestart") == 0) else ("FAIL" if t.get("arm") == "posted" else "INCONCLUSIVE")
    return "INCONCLUSIVE"


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        freeze(sys.argv[2])
    else:
        score(sys.argv[2], sys.argv[3], sys.argv[4])
