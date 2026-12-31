"""Separate blind route study. No portable credit or automatic switching."""

from alternatives import (
    sp,
    Path,
    json,
    sys,
    secrets,
    check,
    peer,
    validate,
    Desk,
    local,
    empty,
    transition,
    inspect,
    execute,
)
from roles import sample, demand, tariff, cost, PRIMES, CLIENTS
from study22 import R, V, HERE, sha, put
import os, time, hashlib

ARMS = ("local", "direct", "central", "replicated")
POLICIES = ("fixed", "optimizer", "adaptive")


def get(p):
    return json.loads(p.read_bytes())


def digest(seed):
    return hashlib.sha256(seed.encode()).hexdigest()


def mixed(folder, exe, policy, seed):
    """Offers in separate streams. The buyer wallet binds slot before either desk sees it."""
    folder.mkdir()
    pin = secrets.token_hex(32)
    keys = {"domain": pin}
    prices = {s: sum(tariff(2, cost(seed, s))) for s in PRIMES}
    ps = {}
    desks = {}
    book = empty()
    records = []
    try:
        for n in CLIENTS + PRIMES:
            p = sp.Popen(
                [exe, n, pin, str(prices.get(n, 0))],
                stdin=sp.PIPE,
                stdout=sp.PIPE,
                cwd=folder,
                text=True,
            )
            ps[n] = p
            keys[n] = p.stdout.readline().strip()
        for mode in ("direct", "replicated"):
            d = folder / mode
            d.mkdir()
            put(d / "anchors.json", keys)
            desks[mode] = Desk(d, mode)
        memory = {n: [1, 10] for n in CLIENTS}
        for shift in range(6):
            for buyer in CLIENTS:
                start = time.perf_counter_ns()
                g = demand(seed, shift, buyer)
                miss, total = memory[buyer]
                options = []
                # Only public quote data and completed observations enter this policy.
                for route in desks:
                    for seller in PRIMES[: 3 if shift else 2]:
                        t = [
                            pin,
                            route,
                            buyer,
                            seller,
                            str(shift),
                            str(g["a"]),
                            str(g["b"]),
                            str(prices[seller]),
                        ]
                        quote = peer(ps[seller], "quote", t, keys)
                        loss = max(0, g["value"] - prices[seller])
                        risk = (
                            loss
                            * (miss if policy == "adaptive" else 1)
                            // (total if policy == "adaptive" else 10)
                        )
                        surcharge = 14000 if route == "replicated" else risk
                        if policy == "fixed":
                            surcharge = 14000 if route == "replicated" else 18000
                        options.append(
                            (prices[seller] + surcharge + 20000, route, t, quote)
                        )
                score, route, t, quote = min(options)
                row = dict(
                    buyer=buyer,
                    shift=shift,
                    offers=[x[:3] for x in options],
                    history=list(memory[buyer]),
                    goal=g,
                )
                if (
                    score > min(g["local"], g["value"])
                    or book["gross"][buyer] + int(t[-1]) > 1000000
                ):
                    made = g["local"] < g["value"]
                    row.update(
                        route="local" if made else "abstain",
                        net=g["value"] - g["local"] if made else 0,
                        use=bool(local(g)) if made else False,
                    )
                else:
                    op = [t, [quote, peer(ps[buyer], "reserve", t, keys)]]
                    desks[route].commit(op)
                    transition(book, op, keys)
                    delivery = peer(ps[t[3]], "deliver", t, keys)
                    # Withhold bilateral acknowledgment only AFTER a live reservation.
                    outage = (
                        sample(seed, shift, "ack-" + buyer) % 100
                        < (0, 5, 35, 55, 20, 0)[shift]
                    )
                    used = not outage or route == "replicated"
                    if route == "direct":
                        memory[buyer] = [miss + int(outage), total + 1]
                    if used:
                        close = [
                            t,
                            (
                                [delivery]
                                if route == "replicated"
                                else [delivery, peer(ps[buyer], "accept", t, keys)]
                            ),
                        ]
                        desks[route].commit(close)
                        transition(book, close, keys)
                        check(validate(delivery, "deliver", t, keys)[10] == local(g))
                    row.update(
                        route=route,
                        ackLost=outage,
                        use=used,
                        net=(g["value"] if used else 0)
                        - int(t[-1])
                        - 20000
                        - 14000 * (route == "replicated"),
                    )
                records.append(dict(row, elapsed=time.perf_counter_ns() - start))
        put(folder / "outcomes.json", dict(book=book, rows=records))
    finally:
        for desk in desks.values():
            desk.close()
        for p in ps.values():
            if p.poll() is None:
                p.stdin.close()
                check(p.wait(5) == 0)
    return dict(
        net=sum(x["net"] for x in records),
        actions=[x["route"] for x in records],
        uses=sum(x["use"] for x in records),
        uncertain=len(book["pending"]),
    )


def run():
    d = R / "alternatives"
    d.mkdir()
    exe = V / "tmp" / ("peer-" + secrets.token_hex(8))
    sp.run(
        ["go", "build", "-trimpath", "-o", exe, HERE / "peer.go"],
        env=dict(
            os.environ,
            CGO_ENABLED="0",
            GOPROXY="off",
            GOWORK="off",
            GOTOOLCHAIN="local",
        ),
        check=True,
        timeout=180,
    )
    blind = [secrets.token_hex(32) for _ in range(3)]
    native = get(R / "native/plan.json")
    put(
        d / "freeze.json",
        dict(
            code={
                f: sha(HERE / f)
                for f in (
                    "alternatives.py",
                    "choice.py",
                    "peer.go",
                    "packet.json",
                    "roles.py",
                )
            },
            exe=sha(exe),
            matched=native["commitments"],
            separate=list(map(digest, blind)),
            policies=POLICIES,
            recorded=time.time(),
            scope="Supplementary, registered after native trial. Same workloads and firm costs. Different custody, no industrial subcontractor stage or native warranty.",
        ),
    )
    for mode in ("direct", "replicated"):
        execute(d / ("lost-" + mode), exe, mode, "fixture", True)
    summaries = []
    for i in range(3):
        name = "market" + str(i)
        seed = (R / "native" / name / "input").read_text().strip()
        check(digest(seed) == native["commitments"][name])
        comparison = {}
        for mode in ARMS:
            directory = d / (name + "-" + mode)
            execute(directory, exe, mode, seed)
            comparison[mode] = inspect(directory)
        routes = {
            policy: mixed(d / (name + "-" + policy), exe, policy, blind[i])
            for policy in POLICIES
        }
        summaries.append(dict(matched=comparison, choice=routes))
    put(d / "reveal.json", blind)
    put(d / "summary.json", summaries)


if __name__ == "__main__":
    run()
