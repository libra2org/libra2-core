"""Preregistered bilateral purchase and portability measurements. No native value imputation."""

import json, time, os, secrets, hashlib, sys, statistics
from pathlib import Path
from interop import exchange
from profile import consume, produce, require, journal, digest
from release import put, source, sha, R
from replication import drill


def freeze(d):
    d.mkdir()
    plan = dict(
        hypothesis="With the same accepted price, how much useful value is left after recovering a signed prefix?",
        format=1,
        blocks=3,
        opportunities=12,
        shifts=6,
        profiles=["rail/1", "schedule/1"],
        limit=1000000,
        unit="test octas under bilateral claim only",
        cost=180000,
        quote=198000,
        policy="Each of two principals chooses an outside option or buys based on its private ceiling, ordinary gross never replenishes. Anonymous key pairs are opportunity-specific. Gross is a local policy control.",
        commitments=[],
        code=source(),
        unknown=[
            "human integration",
            "independent administration",
            "counterparty default risk",
        ],
        controls="same exact transcript under original process, durable prefix reload, documented export, no export and ALink replay. Crash location after reserve. No future demand assumed. Three replica exercise separately after first accepted trade in each block. No synthetic native row.",
    )
    for i in range(3):
        key = secrets.token_hex(32)
        (d / ("seed" + str(i))).open("x").write(key)
        plan["commitments"].append(digest(key))
    put(d / "plan.json", plan)
    (d / "plan.sha256").open("x").write(sha(d / "plan.json"))


def opportunity(seed, profile, i):
    draw = lambda tag, n: int(digest(seed + profile + str(i) + "/" + tag), 16) % n
    if profile == "schedule/1":
        job = lambda j: ".".join(
            str(x)
            for x in (
                1 + draw("duration" + str(j), 9),
                1 + draw("deadline" + str(j), 23),
                1 + draw("weight" + str(j), 99),
                draw("dependency" + str(j), j + 1),
            )
        )
        spec = "-".join(job(j) for j in range(5))
        local = consume(profile, spec, "12345")
        # Estimate useful gain with a bounded, feasible heuristic. No future provider result enters the choice.
        heuristic = max(consume(profile, spec, order) for order in feasible(spec))
        outside = max(0, (heuristic - local) * 8000)
    else:
        a = 24 + draw("a", 31)
        b = 15 + draw("b", 78 - a)
        spec = str(a) + "." + str(b)
        outside = 125000 + draw("alternative", 200001)
    return spec, outside


def feasible(spec):
    for s in ["12345", "21345", "13245", "12435", "12354", "31245", "41235", "51234"]:
        try:
            consume("schedule/1", spec, s)
        except ValueError:
            continue
        yield s


def sample(d):
    cfg = json.loads((d / "introduction.json").read_bytes())
    lines = (d / "0/journal").read_text().splitlines()
    require(
        lines == (d / "1/journal").read_text().splitlines() and journal(lines, cfg) == 5
    )
    saved = "\n".join(lines[:3]) + "\n"
    exported = json.dumps({"prefix": lines[:3], "base": cfg["base"]}, sort_keys=True)
    times = {}
    for kind in ("uninterrupted", "restart", "vendor", "alink", "no-export"):
        samples = []
        for i in range(7):
            at = time.perf_counter_ns()
            if kind == "no-export":
                recovered = []
            elif kind == "vendor":
                recovered = json.loads(exported)["prefix"]
            elif kind == "uninterrupted":
                recovered = lines[:3]
            elif kind == "restart":
                recovered = (d / "0/journal").read_text().splitlines()[:3]
            else:
                recovered = saved.encode().decode().splitlines()
            n = journal(recovered, cfg)
            require(n == (0 if kind == "no-export" else 3))
            samples.append(time.perf_counter_ns() - at)
        times[kind] = int(statistics.median(samples))
    return dict(
        medianNS=times,
        exportBytes=len(exported),
        wireBytes=len(saved),
        recovered="encumbered",
        withoutExport="unknown",
    )


def run(d):
    plan = json.loads((d / "plan.json").read_bytes())
    require(
        sha(d / "plan.json") == (d / "plan.sha256").read_text()
        and plan["code"] == source()
    )
    with (d / "started").open("x") as f:
        f.write(str(time.time()))
    summary = []
    for block, commitment in enumerate(plan["commitments"]):
        key = (d / ("seed" + str(block))).read_text()
        require(digest(key) == commitment)
        for profile in plan["profiles"]:
            path = d / (str(block) + "-" + profile.split("/")[0])
            path.mkdir()
            gross = [0, 0]
            rows = []
            for i in range(12):
                spec, ceiling = opportunity(key, profile, i)
                buyer = i % 2
                budget = min(ceiling, 1000000 - gross[buyer])
                result = exchange(
                    path / str(i), profile, spec, bool((i + block) % 2), outside=budget
                )
                spend = result.get("price", 0)
                require(spend <= budget and (spend == 0) == (budget < 198000))
                row = dict(
                    shift=i // 2,
                    buyer=buyer,
                    service=profile,
                    input=spec,
                    ceiling=ceiling,
                    price=spend,
                    decision=result["outcome"],
                    customerDelta=0,
                )
                if spend:
                    gross[buyer] += spend
                    row["replay"] = sample(path / str(i))
                    if profile == "schedule/1":
                        row["customerDelta"] = (
                            8000
                            * (
                                result["result"]["value"]
                                - consume(profile, spec, "12345")
                            )
                            - spend
                        )
                    else:
                        row["customerDelta"] = ceiling - spend
                    if sum(gross) == spend:
                        row["recovery"] = drill(path / "voters", path / str(i))
                rows.append(row)
                put(path / (str(i) + ".json"), row)
            summary.append(
                dict(
                    block=block,
                    profile=profile,
                    purchases=sum(x["price"] > 0 for x in rows),
                    opportunities=len(rows),
                    gross=gross,
                    customerDifferenceBeforeSwitchAndOperatingCost=sum(
                        x["customerDelta"] for x in rows
                    ),
                )
            )
            print(json.dumps(summary[-1]), flush=True)
    put(d / "summary.json", summary)


if __name__ == "__main__":
    d = R / "bilateral"
    freeze(d)
    run(d)
