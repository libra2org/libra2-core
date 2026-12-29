"""Evidence-driven conformance checks, including negative tests on disposable data only."""

from accounting import *
import random, copy
from recovery import drills
from contract import generate, PATH, schema
from intelligence import authorize
from skills import pack, inspect


def rejected(fn):
    try:
        fn()
    except Exception:
        return True
    return False


def run(d):
    public = load(d, "public")
    events = load(d, "dialogs")
    queues = load(d, "queues")
    t = load(d, "trades")
    users = load(d, "verified-users")
    native = load(d, "native")
    ids = decode(events, public, queues)
    result = replay(d, ids)
    q = load(d, "quorum")
    schedule = load(d, "reconstruction")
    trace = load(d, "consensus")
    books = load(d, "books")
    loss = load(d, "loss")
    seen = collections.Counter()
    for b, frames in events.items():
        for req, reply in frames:
            r = req["body"]
            m = r["method"]
            seen[m] += 1
            v = reply["body"]["result"]
            if "pair" in v:
                schema(m, r["params"]["input"])
                schema(m, v["pair"][1]["body"]["result"], True)
            else:
                schema(m, r["params"])
                schema(m, v, True)
    spec = json.loads(PATH.read_bytes())
    check(spec == generate())
    for method, entry in spec["methods"].items():
        check(rejected(lambda: schema(method, entry["negative"]["params"])))
    check(rejected(lambda: schema("mcp.pay", {})))
    check(len(set((x["client"], x["gateway"]) for x in t if not x["round"])) == 9)
    check(len(t) == 18 and all(x["gateway"] != x["replacement"] for x in t))
    check(len(loss["removed"]) == 9)
    for a in loss["removed"]:
        check(not (Path(os.environ["V"]) / "private" / d.name / "peers" / a).exists())
    for b in events:
        check(public["peers"]["gate" + b[-1]]["key"] != public["peers"]["spare" + b[-1]]["key"])
    check(len([o for o in ids.values() if o["reinvested"] == o["ticket"]["amount"]]) == 9)

    def count(f, success=True):
        return sum(x["function"] == f and bool(x["success"]) == success for x in users)

    def altered(method, field):
        x = copy.deepcopy(events)
        q, r = next((a, b) for a, b in x["buyer0"] if a["body"]["method"] == method)
        if field == "signature":
            r["signature"] = "00" * 64
        elif field == "price":
            q["body"]["params"]["input"]["bid"] += 1
        elif field == "swapped":
            r.update(x["buyer1"][0][1])
        else:
            q["body"][field] = "unknown"
        return rejected(lambda: decode(x, public, queues))

    failed = [x["status"] for x in native if not x["success"] and x["function"] == "reserve"]
    trial = books["trial"]
    checks = {}

    def test(i, pred, detail):
        check(pred, detail)
        checks["C%02d" % i] = detail

    test(1, altered("market.discover", "actor"), "capability actor substitution rejected")
    test(
        2,
        count("vote") == 2 and count("vote", False) >= 1 and len(trial["votes"]) == 0,
        "duplicate governance approval fails",
    )
    seats = {tuple(s["rank"]) for s in schedule["schedules"].values()}
    test(
        3,
        all(sorted(s) == list(range(7)) for s in seats) and len(schedule["relationships"]) == 7,
        "seven seats reconstructed without market signals",
    )
    test(
        4,
        altered("intent.authorize", "actor") and count("catalog", False) == 1,
        "invalid principal and old delegate rejected",
    )
    test(
        5,
        not any(x["role"] in ("north", "south") for x in native)
        and rejected(lambda: schema("market.discover", {"skill": "cut", "spend": 1})),
        "directory has no native signer",
    )
    test(
        6,
        rejected(lambda: schema("intent.submit", events["buyer0"][0][0])) and count("settle") == 18,
        "non-ticket rejected",
    )
    test(
        7,
        rejected(lambda: inspect([60, 50], [], [[60, 50]])) and count("certify") == 18,
        "infeasible delivery rejected",
    )
    test(
        8,
        all(x["function"] in ("found", "certify") for x in native if x["role"] == "verifier"),
        "reviewer paid from explicit reservations only",
    )
    test(
        9,
        altered("recovery.inspect", "swapped") and all(x["stage"] == 5 for x in ids.values()),
        "signed response substitution rejected, native sequence checked",
    )
    test(
        10,
        count("settle", False) == 9 and result["settled"] == 18,
        "post-loss duplicate execution denied",
    )
    test(
        11,
        altered("recovery.inspect", "to") and len(loss["removed"]) == 9,
        "replacement bound to enrolled buyer",
    )
    test(
        12,
        count("cancel") == 2 and count("close", False) == 1 and len(failed) >= 4,
        "unresolved orders block closure and consume exposure",
    )
    test(
        13,
        rejected(lambda: authorize({"steps": ["cut", "inspect", "vote"]}, 999))
        and rejected(lambda: authorize({"steps": ["cut", "inspect"]}, 139)),
        "model authority and budget violations denied",
    )
    test(14, altered("agreement.accept", "price"), "changed price invalidates agreement")
    test(
        15,
        all(o["sale"] > 0 for o in ids.values())
        and not any(x["role"].startswith("wallet") and x["function"] == "cancel" for x in native),
        "payment precedes consumption, no buyer cancellation of approved work",
    )
    test(
        16,
        int(trial["generation"]) == 3 and not trial["active"] and count("succeed", False) == 1,
        "insufficient votes fail, successor cannot inherit owner balance",
    )
    test(
        17,
        len(trial["orders"]) == 2 and len(failed) >= 4 and count("reserve") == 20,
        "overlapping reservations, vendor and reviewer limits",
    )
    test(
        18,
        count("close", False) == 1
        and count("close") == 1
        and all(int(r["stage"]) == 6 for r in trial["orders"]),
        "winding down requires liability release",
    )
    test(
        19,
        altered("delivery.consume", "signature") and altered("verification.check", "domain"),
        "independent evidence and deployment binding",
    )
    test(
        20,
        trace["conflicts"] == 0
        and q["four"] == q["after"]
        and min(q["four"]) > q["five"]
        and min(v["end"] for v in schedule["relationships"]) >= users[-1]["version"],
        "five advance, four stall, original databases catch up",
    )
    rng = random.Random(13017)
    for _ in range(500):
        items = [rng.randint(1, 100) for _ in range(rng.randint(1, 7))]
        stock = [rng.randint(1, 100) for _ in range(3)]
        bins = pack(items, stock)
        check(inspect(items, stock, bins) <= len(pack(items, [])))
        check(rejected(lambda: inspect(items + [1], stock, bins)))
    # Measured inclusion delays are client-side, never wall-clock proof timestamps.
    dist = sorted(x["ms"] for x in native if x["function"] == "settle" and x["success"])
    perf = dict(
        milliseconds={str(k): dist[math.ceil(len(dist) * k / 100) - 1] for k in (50, 95, 99)},
        rounds=len(trace["rounds"]),
        timedOutRounds=sum(any(v[1] for v in r["replicas"].values()) for r in trace["rounds"]),
        conflicts=trace["conflicts"],
        failedGas=sum(u["gas"] - u["refund"] for u in users if not u["success"]),
        signedBytes=sum(t["bytes"] for t in native),
        salesPerSecond=len(t) / loss["seconds"],
        epochs=len(schedule["schedules"]),
        mode="e2p1c1",
    )
    report = dict(
        checks=checks,
        recovery=drills(d),
        propertyCases=500,
        methods=seen,
        negativeMethods=len(spec["methods"]),
        limits=failed,
        performance=perf,
    )
    (d / "controls.json").write_text(json.dumps(report, indent=2))
    print(len(checks), "bounded checks", perf)


if __name__ == "__main__":
    run(run_dir())
