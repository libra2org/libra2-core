"""Offline evidence, replay, service comparison and invoice inspection."""

import html, os, sys, json, shutil
from collections import Counter
from pathlib import Path
from study22 import HERE, R, V, CASES, check, sha, put
from audit22 import runpath, replay, rebuild
from reports import verify_products
from choice import get, digest, ARMS, POLICIES
from alternatives import inspect, local, transition, empty
from roles import CLIENTS, KEEPERS, PRIMES, SHOPS, cost
from timing21 import distribution


def trials():
    return [R / "native" / name for name in CASES] + [R / "interruptions", R / "quorum"]


def interruptions(d, data):
    windows = get(d / "windows.json")
    matched = []
    for n, (sdk, phase) in windows.items():
        (row,) = [
            json.loads(x)
            for x in (runpath(d) / (n + "-business.ndjson")).read_text().splitlines()
            if json.loads(x)["event"] == "reconciled"
        ]
        (tx,) = [v for v in data["versions"] if v["tx"] == "0x" + row["tx"]]
        check(
            row["sdk"] == sdk
            and phase == row["phase"]
            and tx["payer"] == data["roles"][n]["address"]
            and tx["version"] == row["version"]
        )
        matched.append((sdk, phase))
    check(
        set(matched)
        == {
            (s, p)
            for s in ("typescript", "python", "rust")
            for p in ("signed", "submitted", "final")
        }
    )


def audit():
    plan = get(R / "native/plan.json")
    rows = []
    for d in trials():
        root = runpath(d)
        data = replay(root, V / "blst.dylib")
        if d.name == "interruptions":
            interruptions(d, data)
        elif d.name == "quorum":
            window = get(root / "partition.json")
            check([v["seats"] for v in window["losses"]] == [6, 5])
            check(all(min(v["after"]) > max(v["before"]) for v in window["losses"]))
            check(all(max(v) == max(window["isolated"]) for v in window["recovery"]))
            check(min(window["healed"]) > max(window["isolated"]))
        else:
            check(
                digest(get(root / "reveal.json")["seed"]) == plan["commitments"][d.name]
            )
            att = get(d / "attempt.json")
            check(att["returncode"] == 0 and att["log"] == sha(d / "output.log"))
        path = d / "report.json"
        if not path.exists() and not (R / "checksums.sha256").exists():
            put(path, data)
        check(data == get(path), d.name + " report")
        rows.append(data)
        print(
            d.name,
            data["users"],
            data["paid"],
            data["refunds"],
            data["escrow"],
            flush=True,
        )
    check(len(set(x["pin"] for x in rows)) == len(rows))
    print(verify_products([x for x in rows if not x["escrow"]]))
    print("deployments", len(rows), "users", sum(x["users"] for x in rows))
    from service import inspect as probe

    probe()
    compare()


def alternatives():
    d = R / "alternatives"
    commitments = get(d / "freeze.json")
    check(list(map(digest, get(d / "reveal.json"))) == commitments["separate"])
    result = get(d / "summary.json")
    check(len(result) == 3)
    check(
        inspect(d / "lost-direct")["open"] == 1
        and inspect(d / "lost-replicated")["open"] == 0
    )
    for i, block in enumerate(result):
        name = f"market{i}"
        for mode in ARMS:
            path = d / (name + "-" + mode)
            check(inspect(path) == block["matched"][mode])
            choices = get(R / "native" / name / "report.json")["choices"]
            needs = {(x["customer"], x["need"]["lot"]): x["need"] for x in choices}
            check(
                len(needs) == 12
                and all(
                    needs[x["customer"], x["goal"]["lot"]] == x["goal"]
                    for x in get(path / "outcomes.json")["rows"]
                )
            )
        for policy in POLICIES:
            directory = d / (name + "-" + policy)
            outcomes = get(directory / "outcomes.json")
            keys = get(directory / "direct/anchors.json")
            check(keys == get(directory / "replicated/anchors.json"))
            ledger = empty()
            import sqlite3

            logs = []
            for db in (directory / "replicated").glob("*.db"):
                with sqlite3.connect(
                    db.as_uri() + "?mode=ro&immutable=1", uri=True
                ) as c:
                    logs.append(
                        [
                            json.loads(x[0])
                            for x in c.execute("select entry from votes order by slot")
                        ]
                    )
            check(len(logs) == 3 and logs[0] == logs[1] == logs[2])
            p = directory / "direct/bilateral.ndjson"
            for entry in logs[0] + (
                [json.loads(x) for x in p.read_text().splitlines()]
                if p.exists()
                else []
            ):
                transition(ledger, entry, keys)
            check(ledger == outcomes["book"])
            check(
                block["choice"][policy]["net"]
                == sum(x["net"] for x in outcomes["rows"])
            )
    return result


def accounts(d):
    data = get(d / "report.json")
    seed = get(runpath(d) / "reveal.json")["seed"]
    roles = data["roles"]
    jobs = data["jobs"]
    identities = {r["address"]: n for n, r in roles.items()}
    billed = Counter()
    for name, r in roles.items():
        billed[name.split("-")[0]] += r["gas"]
    providers = {}
    for n in ("registry", "steward", *KEEPERS, *PRIMES, *SHOPS):
        stage = [j for j in jobs if identities[j["supplier"]] == n and j["state"] == 4]
        receipts = (
            sum(j["price"] - 40000 for j in stage)
            + roles[n].get("earned", 0)
            + dict(registry=30000, steward=10000).get(n, 0) * data["paid"]
        )
        inputs = sum(
            j["price"] for j in jobs if identities[j["root"]] == n and j["state"] == 4
        )
        basis = sum(cost(seed, n) for j in stage if j["stage"] != 3)
        # Net gas includes all signed attempts in this deployment. The keeper
        # basis is a forecast, not an additional observed cost.
        providers[n] = dict(
            receipts=receipts,
            gas=billed[n],
            inputs=inputs,
            productionProxy=basis,
            marginBeforeUnmeasuredCosts=receipts - inputs - basis - billed[n],
        )
    return dict(
        roles=roles,
        operators=providers,
        gas=billed,
        protected=data["protected"],
        vault=data["vault"],
        escrow=data["escrow"],
        reserve=data["reserve"],
        contingent=data["contingent"],
        remaining=3000000 - sum(x["gross"] for x in data["people"]),
        authority={
            identities[x["id"]]: dict(
                gross=x["gross"],
                credit=x["credit"],
                generation=x["generation"],
                open=x["open"],
            )
            for x in data["people"]
        },
        unknown=[
            "standby",
            "proof hosting",
            "capital market",
            "administration",
            "wind-down",
            "independent custody",
        ],
    )


def comparison(block, index):
    d = R / "native" / f"market{index}"
    data = get(d / "report.json")
    book = accounts(d)
    gas = sum(book["gas"][n] for n in CLIENTS)
    orders = [j for j in data["jobs"] if j["stage"] == 1]
    spend = sum(j["price"] for j in data["jobs"] if j["stage"] != 2 and j["state"] != 5)
    exposure = sum(x["ceiling"] for x in data["covers"])
    awards = sum(b["earned"] for b in data["bids"])
    observed = outside = count = trade = 0
    latency = []
    for x in data["choices"]:
        buyer = x["customer"]
        g = x["need"]
        if x["choice"] is None and g["local"] < g["value"]:
            # Local production is measured after the native run, independently.
            # This yields a supplemented estimate, not a wall-time observation.
            check(len(local(g)) == 2 * (g["a"] + g["b"]))
            outside += g["value"] - g["local"]
            count += 1
        for row in (runpath(d) / (buyer + "-business.ndjson")).read_text().splitlines():
            y = json.loads(row)
            if y["event"] == "used" and y["lot"] == g["lot"]:
                ms = y["ms"] - x["ms"]
                check(ms >= 0)
                latency.append(ms)
                if ms <= 140000:
                    observed += g["value"]
                    trade += 1
    net = observed - spend - 20000 * len(orders) - gas - awards - (exposure + 99) // 100
    best = max(x["net"] for x in block["matched"].values())
    choices = block["choice"]
    return dict(
        block=index,
        opportunities=len(data["choices"]),
        ordered=len(orders),
        covered=sum(bool(x["ceiling"]) for x in data["covers"]),
        gas=gas,
        commercial=spend,
        maximumCallTotal=exposure,
        awards=awards,
        observedRails=trade,
        choiceToUseMs=distribution(latency),
        nativeOnly=net,
        outsideSupplement=outside,
        outsideJobs=count,
        supplemented=net + outside,
        matched=block["matched"],
        pairedPerOpportunity=(net + outside - best) / 12,
        minimumImprovement=max(10000, abs(best) / 240),
        choice=choices,
        learningDelta=choices["adaptive"]["net"]
        - max(choices[p]["net"] for p in ("fixed", "optimizer")),
        changedVsOptimizer=sum(
            a != b
            for a, b in zip(
                choices["adaptive"]["actions"],
                choices["optimizer"]["actions"],
                strict=True,
            )
        ),
    )


def compare():
    results = [comparison(x, i) for i, x in enumerate(alternatives())]
    print(json.dumps(results, indent=2))
    return results


def observatory():
    out = R / "review"
    out.mkdir()
    put(out / "blocks.json", compare())
    put(out / "operators.json", {d.name: accounts(d) for d in trials()})
    put(
        out / "versions.json",
        {d.name: get(d / "report.json")["versions"] for d in trials()},
    )
    fragments = []
    links = []
    for d in trials():
        x = get(d / "report.json")
        names = {v["address"]: k for k, v in x["roles"].items()}
        quote = {names[b["keeper"]]: b["price"] for b in x["bids"]}
        for j, c in zip(x["jobs"], x["covers"], strict=True):
            key = j["id"]
            buyer = names[j["root"]]
            seller = names[j["supplier"]]
            proof = [
                {**v, "payer": names[v["payer"]]}
                for v in x["versions"]
                if v["job"] == key
            ]
            remaining = 1000000 - next(
                p["gross"] for p in x["people"] if p["id"] == j["root"]
            )
            consumed = (
                any(
                    p["lot"] == j["lot"] and p["owner"] == j["owner"]
                    for p in x["products"]
                )
                and j["state"] == 4
            )
            choices = [
                q
                for q in x["choices"]
                if q["customer"] == names[j["owner"]] and q["need"]["lot"] == j["lot"]
            ]
            details = dict(
                principal=buyer,
                supplier=seller,
                terms=j,
                compensation=c,
                keeperQuotes=quote,
                choices=choices,
                finalUse=consumed,
                remainingGross=remaining,
                sharedRemaining=3000000 - sum(p["gross"] for p in x["people"]),
                eligible="Any account may advance a mature claim. Only a registered bidder can earn. A preferred offer leads for 12 s.",
                winner=names.get(c["winner"]),
                proof=proof,
            )
            label = f"{d.name} · {buyer} → {seller} · {key[:8]}"
            links.append(f'<a href="#i{key}">{label}</a>')
            fragments.append(
                f'<article id="i{key}"><h2>{label}</h2><a href="#top">All invoices</a><pre>{html.escape(json.dumps(details,indent=2))}</pre></article>'
            )
    (out / "index.html").write_text(
        """<!doctype html><html lang=en><meta charset=utf-8><meta name="viewport" content="width=device-width,initial-scale=1"><title>The last invoice</title><style>body{font:16px/1.5 system-ui;margin:auto;max-width:84ch;padding:1rem;background:#f5f7fa;color:#142b38}a{display:block;color:#124b79;padding:.4rem}article{display:none}article:target{display:block}body:has(:target) nav{display:none}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:white;padding:1rem}</style><h1>The last invoice</h1><p>Private chain 4 · Test octas · HOLD</p><nav>"""
        + "".join(links)
        + "</nav>"
        + "".join(fragments)
        + "</html>"
    )


if __name__ == "__main__":
    op = sys.argv[1]
    if op == "rebuild":
        for d in trials():
            print(json.dumps(rebuild(d)), flush=True)
    elif op in ("seal", "checksums"):
        from study import seal

        if op == "seal":
            audit()
        seal(op == "checksums")
    elif op == "audit":
        audit()
    elif op in ("compare", "economics"):
        compare()
    elif op == "observatory":
        observatory()
    else:
        raise ValueError(op)
