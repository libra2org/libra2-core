"""Precommit the complete registry. Each child gets one current deployment only."""

import statistics as st, hashlib, random, traceback, math, json, os, sys, time
from market import R, V, HERE, BIN, trial, load, put
from worlds import release, private_score, CASES, ARMS
from account import account
from allocation import candidate


def source():
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [
            HERE / (f + ".py")
            for f in [
                "allocation",
                "worker",
                "runtime",
                "check",
                "market",
                "worlds",
                "account",
                "campaign",
            ]
        ]
        + [BIN / "evidence", BIN / "libra2-node"]
    }


def freeze():
    assert not (R / "protocol.json").exists()
    seeds = V / "private" / ("seeds-" + R.name + ".json")
    assert not seeds.exists()
    nominee = load(R / "train.json")["nominee"]
    sd = {}
    for case in CASES:
        pilot = [release("pilot-power-" + str(i), case) for i in range(10)]
        delta = [
            (private_score(x, nominee) - private_score(x, "fixed")) / 30 for x in pilot
        ]
        sigma = st.stdev(delta)
        sd[case] = dict(
            sd=sigma, n_at_half_unit=math.ceil(((4.5 + 0.84) * sigma / 0.5) ** 2)
        )
    registry = []
    keys = {}
    for i in range(10):
        for case in CASES:
            key = case + str(i)
            keys[key] = os.urandom(32).hex()
            policies = ARMS.copy()
            random.Random(key).shuffle(policies)
            for arm in policies:
                registry.append([case, i, arm, "direct", 3])
            if i == 0:
                registry.extend(
                    [[case, i, "fixed", k, 3] for k in ("replicated", "native")]
                )
                if case == "reversal":
                    registry.extend(
                        [[case, i, "fixed", "native", j] for j in (1, 0, 2)]
                    )
                    registry.append([case, i, "adaptive", "native", 3])
    put(seeds, keys)
    put(
        R / "protocol.json",
        dict(
            version=6,
            registry=registry,
            nominee=nominee,
            power=sd,
            source=source(),
            commitments={
                k: hashlib.sha256(v.encode()).hexdigest() for k, v in keys.items()
            },
            deadline=35,
            protocol="All 30 releases. Each unresolved or late job loses 4 and benefit. Use window duration for a missing application. One replay after operational failure. Keep all failed rows. Any missing arm prevents promotion. Stop after registry. No sequential testing.",
            primary="Within each of three direct scenarios compare adaptive minus fixed full units/demand and fraction on time. Paired independent worlds, conservative simultaneous Student intervals +/- 4.5 standard errors (df=9, six contrasts); exploratory if diagnostics or budget fail. All lowers >0.5 and >-0.03 respectively, no safety violations. No automatic deployment.",
            costs="account.py pinned. Prices are transfers. One-host loopback octets upper proxy. Setup, shutdown and replica audit charged. No measured watts or off-host archive. Pilot budget limits native to index zero only, exploratory.",
        ),
    )
    print(sd, flush=True)


def registry():
    p = load(R / "protocol.json")
    assert p["source"] == source(), "frozen code changed"
    seeds = load(V / "private" / ("seeds-" + R.name + ".json"))
    assert p["commitments"] == {
        k: hashlib.sha256(v.encode()).hexdigest() for k, v in seeds.items()
    }
    return p, seeds


def run(shard):
    p, seeds = registry()
    for idx, row in enumerate(p["registry"]):
        case, i, arm, kind, opt = row
        if ("live" if kind != "direct" else str(i % 2)) != shard:
            continue
        out = R / f"arm-{idx}.json"
        if out.exists():
            continue
        seed = seeds[case + str(i)]
        for attempt in (0, 1):
            error = R / f"failure-{idx}-{attempt}.json"
            if error.exists():
                continue
            print(idx, row, attempt, flush=True)
            start = time.time_ns()
            try:
                folder = trial(seed, case, arm, kind, opt, p["nominee"])
                values = account(R / folder, release(seed, case))
                put(out, dict(row=row, folder=folder, attempt=attempt, values=values))
                break
            except Exception:
                put(
                    error,
                    dict(
                        row=row,
                        attempt=attempt,
                        start=start,
                        end=time.time_ns(),
                        detail=traceback.format_exc(),
                    ),
                )
                traceback.print_exc()
                if attempt == 0:
                    time.sleep(1)
        if not out.exists():
            raise RuntimeError("preserved both failed attempts")


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        freeze()
    else:
        run(sys.argv[1])
