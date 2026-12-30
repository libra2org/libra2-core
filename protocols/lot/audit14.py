"""Cold reader. No online RPC, signers, private databases or REST balances as inputs to decisions."""

import collections, tempfile, shutil, math
from proof import *

R = Path(os.environ["R"])


def runs():
    result = [R / n for n in (R / "campaigns").read_text().splitlines()]
    require(result and len(set(result)) == len(result))
    require(
        all(d.resolve().parent == R.resolve() and not d.is_symlink() for d in result)
    )
    require(len({read(d, "pin") for d in result}) == len(result))
    return result


def write(d, name, x):
    dest = d / (name + ".json")
    if (R / "checksums.sha256").exists():
        require(read(d, name) == x, "sealed results changed")
    else:
        dest.write_text(json.dumps(x, sort_keys=True, indent=2))


def wire(d, dialogs):
    c = read(d, "peers")
    require(read(d, "pin") == c["domain"])
    seen = set()
    reviews = {}
    pairs = set()
    quotes = []
    for q, r in dialogs:
        buyer = q["body"]["actor"]
        seller = q["body"]["to"]
        a = verify(q, c["peers"][buyer]["key"])
        b = verify(r, c["peers"][seller]["key"])
        require(
            b["actor"] == seller
            and a["expires"] == b["expires"]
            and b["request"] == digest(q)
        )
        require(
            a["version"] == b["version"] == VERSION
            and a["domain"] == b["domain"] == c["domain"]
        )
        require(a["id"] not in seen)
        seen.add(a["id"])
        m = a["method"]
        p = schema(m, a["params"])
        v = schema(m, b["result"], True)
        if m == "verify.request":
            require(v == service(dict(c, actor=seller), m, p))
            require(v["terms"] not in reviews)
            reviews[v["terms"]] = [digest(r), v, seller]
        if m == "quote.request":
            require(
                seller == v["seller"]
                and all(p[k] == v[k] for k in ("lot", "revision", "pieces"))
            )
            if p["bid"]:
                require(p["bid"] == v["rate"])
                pairs.add(c["languages"][buyer] + "/" + c["languages"][seller])
                quotes.append([buyer, v])
    return reviews, sorted(pairs), quotes


def invariant(s):
    jobs = s["jobs"]
    require(len(set(j["terms"] for j in jobs)) == len(jobs))
    require(
        s["issued"]
        == s["output"]
        + s["kerf"]
        + s["waste"]
        + sum(x["remaining"] for x in s["stock"])
    )
    require(
        sum(j["units"] for j in jobs) == s["kerf"] and s["output"] == 20 * s["kerf"]
    )
    for i, x in enumerate(s["stock"]):
        require(
            x["locked"] == sum(j["lot"] == i and j["stage"] not in (5, 6) for j in jobs)
        )
    for m in s["members"]:
        require(
            m["busy"]
            == sum(j["seller"] == m["owner"] and j["stage"] not in (5, 6) for j in jobs)
        )
    for i, w in enumerate(s["wallets"]):
        require(w["held"] == sum(j["escrow"] for j in jobs if j["wallet"] == i))
        require(w["held"] + w["spent"] <= w["ceiling"])
        require(
            w["cash"] >= w["reserve"] if w["active"] else w["cash"] == w["held"] == 0
        )
    for j in jobs:
        require(
            j["escrow"]
            == (0 if j["stage"] in (5, 6) else j["count"] * j["rate"] + 80000)
        )
        require(not j["consumed"] or j["stage"] == 5)
    return sum(w["held"] + w["cash"] for w in s["wallets"])


def reject(f):
    try:
        f()
    except Exception:
        return True
    raise ValueError("accepted altered record")


def distribution(series):
    xs = sorted(series)
    return {f"p{p}": xs[math.ceil(p * len(xs) / 100) - 1] for p in (50, 95, 99, 100)}


def check(d):
    txs = read(d, "native")
    users = read(d, "verified-users")
    roster = read(d, "identities")
    account = {a[2:]: name for name, a in roster.items()}
    require(len(account) == len(roster))
    require(len(users) == len(txs) and len(set(t["hash"] for t in txs)) == len(txs))
    agreements = read(d, "agreements")
    dialogs = read(d, "dialogs")
    reviews, pairs, quotes = wire(d, dialogs)
    for k, a in agreements.items():
        require(digest(a) == k and a["pin"] == read(d, "pin"))
        require(
            [
                "buyer" + str(a["wallet"]),
                {f: a[f] for f in METHODS["quote.request"][1].split()},
            ]
            in quotes
        )
    require(len(quotes) == len(agreements))
    with ThreadPoolExecutor(3) as pool:
        proofs = list(pool.map(lambda t: certified(d, t), txs))
    assets = collections.Counter(seed=100_000_000_000)
    gas = collections.Counter()
    seq = collections.Counter()
    earnings = collections.Counter()
    settled = set()
    s = None
    last = 0
    for t, u, v in zip(txs, users, proofs, strict=True):
        who = t["role"]
        require(
            t["version"] > last
            and account[t["sender"]] == who
            and seq[who] == t["sequence"]
        )
        last = t["version"]
        require(
            all(
                u[f] == t[f]
                for f in (
                    "version",
                    "hash",
                    "sender",
                    "sequence",
                    "args",
                    "gas",
                    "function",
                    "success",
                )
            )
        )
        require(v["storage_refund"] == u["refund"])
        gas[who] += v["gas"]
        assets[who] -= v["gas"]
        seq[who] += 1
        f = t["function"]
        args = t["args"]

        def number(i):
            return int.from_bytes(bytes.fromhex(args[i]), "little")

        if who == "seed":
            require(f == "transfer" and t["success"] and number(1) == 80000000)
            assets[who] -= number(1)
            assets[account[args[0]]] += number(1)
        elif f == "publish_package_txn":
            require(who == "publisher" and t["success"])
        else:
            require(v["module"].removeprefix("0x") == roster["publisher"][2:] + "::lot")
            if t["success"]:
                prev = s
                s = v["state"]
                if f == "open":
                    assets[who] -= number(1)
                if f == "close":
                    assets[who] += prev["wallets"][number(0)]["cash"]
                if f == "reserve":
                    j = s["jobs"][-1]
                    a = agreements[j["terms"]]
                    item = prev["stock"][j["lot"]]
                    require(
                        a["seller"] == account[j["seller"]]
                        and a["source"] == item["source"]
                        and a["length"] == item["remaining"]
                    )
                    require(
                        a["revision"] == j["stock_revision"]
                        and a["pieces"] == j["count"]
                        and a["consumer"][2:] == j["consumer"]
                    )
                    require(
                        all(
                            a[z] == j[z]
                            for z in ("lot", "rate", "wallet", "mandate", "deadline")
                        )
                    )
                    require(
                        all(
                            a[z][2:] == s[z]
                            for z in ("backup", "primary", "enterprise")
                        )
                    )
                    require(a["fee"] == 60000 and a["admin"] == 20000)
                if f == "settle":
                    j = prev["jobs"][number(0)]
                    key = j["terms"]
                    require(key not in settled)
                    settled.add(key)
                    receipt, r, verifier = reviews[key]
                    require(
                        receipt == j["receipt"]
                        and verifier == account[j["reviewer"]]
                        and j["artifact"] == r["artifact"]
                    )
                    amount = (
                        j["units"] * j["rate"]
                        if artifact(key, j["units"]) == j["artifact"]
                        else 0
                    )
                    require(amount == r["result"])
                    for party, value in [
                        (verifier, 60000),
                        (account[j["seller"]], amount),
                        ("enterprise", 20000 if amount else 0),
                    ]:
                        assets[party] += value
                        earnings[party] += value
        require(
            min(assets.values()) >= 0
            and sum(assets.values()) + sum(gas.values()) + (invariant(s) if s else 0)
            == 100_000_000_000,
            "cash conservation",
        )
    require(
        dict(assets) == read(d, "balances")
        and s == read(d, "market")
        and settled == set(reviews)
    )
    jobs = s["jobs"]
    require([j["stage"] for j in jobs] == [5, 5, 5, 5, 6, 6, 8, 5])
    queue = sorted([[j["terms"], j["artifact"]] for j in jobs if j["consumed"]])
    require(queue == read(d, "queue") and len(queue) == 4 + jobs[0]["consumed"])
    outage = read(d, "outage")
    require(
        outage["winner"] == jobs[0]["wallet"]
        and min(outage["five"]) > max(outage["four"])
    )
    race = [
        t
        for t in txs
        if t["function"] == "reserve" and t["role"] in ("agentB0", "agentB1")
    ]
    require(len(race) == 2 and sum(t["success"] for t in race) == 1)
    recovery = read(d, "recovery")
    require(
        recovery["hashes"]
        == [
            t["hash"]
            for t in txs
            if t["role"] == "spare"
            and t["sequence"] == 0
            and t["success"]
            and t["function"] == "settle"
        ]
    )
    replicas = read(d, "reconstruction")["relationships"]
    require(len(replicas) == 7 and min(x["users"] for x in replicas) == len(txs))
    # Controlled alterations use disposable copies only.
    reject(lambda: certified(d, dict(txs[0], args=[])))
    dialogs[-1][1]["body"]["expires"] += 1
    reject(lambda: wire(d, dialogs))
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)
        for name in ("pin.json", "deployment.json"):
            shutil.copy(d / name, p / name)
        (p / "proofs").mkdir()
        f = Path("proofs") / (txs[-1]["hash"] + ".bcs")
        (p / f).write_bytes((d / f).read_bytes()[:-1])
        reject(lambda: certified(p, txs[-1]))
    reject(lambda: invariant(dict(s, issued=s["issued"] + 1)))
    events = read(d, "events")
    elapsed = max(e["seconds"] for e in events)
    result = dict(
        pin=read(d, "pin"),
        native=len(txs),
        aborts=sum(not t["success"] for t in txs),
        paid=sum(j["stage"] == 5 for j in jobs),
        reviews=len(reviews),
        applied=len(queue),
        held=sum(w["held"] for w in s["wallets"]),
        assets=sum(assets.values()),
        escrowAndCash=invariant(s),
        gas=sum(gas.values()),
        gasByRole=dict(gas),
        income=dict(earnings),
        material={k: s[k] for k in ("issued", "output", "kerf", "waste")},
        epochs=len(read(d, "reconstruction")["schedules"]),
        pairs=pairs,
        dialogs=len(dialogs),
        mutationsRejected=4,
        inclusionMs=distribution(t["ms"] for t in txs),
        proofMs=distribution(t["proof_ms"] for t in txs),
        reviewMs=distribution(t["elapsed"] for t in read(d, "checks")),
        elapsed=elapsed,
        attemptedPerSecond=round(len(txs) / elapsed, 4),
        race=outage,
    )
    write(d, "audit", result)
    print(d.name, json.dumps(result), flush=True)
    return result


if __name__ == "__main__":
    results = [check(d) for d in runs()]
    pairs = set(p for r in results for p in r["pairs"])
    if len(results) >= 3:
        require(len(pairs) == 9)
