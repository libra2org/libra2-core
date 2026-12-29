"""Offline proof export and independent integer reconstruction from closed epochs."""

from native import *


def decisions(x, trace, i):
    result = {}
    for es, replicas in trace["snapshots"].items():
        if str(i) not in replicas:
            continue
        snap = replicas[str(i)]
        e = int(es)
        mode = snap["mode"].lower()
        if mode not in ("adaptive", "explore", "inverted", "fixed") and not mode.startswith(
            ("e1", "e2")
        ):
            continue
        seats = x["boundaries"][e - 1][1]
        need(seats == snap["seats"].strip("[]").split(", "), "wrong roster")
        pairs = [[0, 0] for _ in seats]
        recent = mode.startswith("e2")
        cp = 0
        if e > 2 and mode != "fixed":
            cp = x["boundaries"][e - 1][0]
            old = x["boundaries"][e - 2][1]
            blocks = [r for r in x["blocks"] if r[1] == e - 1 and r[0] <= cp][-64:]
            need(bool(blocks), "missing blocks")
            for j, (_, _, height, p, miss) in enumerate(reversed(blocks)):
                need(height == blocks[-1][2] - j, "height gap")
                weight = 2 if recent and j < 16 else 1
                if p in seats:
                    pairs[seats.index(p)][0] += weight
                for k in miss:
                    if old[k] in seats:
                        pairs[seats.index(old[k])][1] += weight
        prior = 4 if recent else 1
        scores = [((a + prior) * 65536) // (a + b + 2 * prior) for a, b in pairs]
        rank = sorted(
            range(7),
            key=lambda k: (
                0 if mode == "fixed" else scores[k] * (1 if mode == "inverted" else -1),
                (k - e) % 7,
            ),
        )
        need(
            (pairs, rank, cp) == (snap["sample"], snap["rank"], snap["checkpoint"]),
            ("schedule", i, e, pairs, rank),
        )
        slots = {}
        for r in trace["rounds"]:
            if r["epoch"] != e or str(i) not in r["replicas"]:
                continue
            n = r["round"]
            period, pos = divmod(max(0, n - 1), 9)
            idx = (
                (n - 1) % 7
                if mode == "fixed"
                else (
                    pos
                    if pos < 7
                    else 0 if pos == 7 else 2 + period % 5 if recent or mode == "explore" else 1
                )
            )
            elected = seats[rank[idx]]
            need(
                elected == r["replicas"][str(i)][0].removeprefix("0x").zfill(64), ("proposer", n, e)
            )
            slots[n] = elected
        result[es] = dict(
            epoch=e,
            policy=mode,
            checkpoint=cp,
            samples=pairs,
            scores=scores,
            rank=rank,
            slots=slots,
        )
    return result


def extract(out, i):
    data = json.loads((out / "deployment.json").read_bytes())
    pin = json.loads((out / "pin.json").read_bytes())
    folder = V / "private" / out.name
    run = sp.run(
        sandbox(
            L / "offline.sb",
            BIN / "agent-wallet",
            "observations",
            folder,
            pin,
            data["anchor"]["waypoint"],
            str(i),
        ),
        capture_output=True,
        timeout=300,
    )
    need(run.returncode == 0, run.stderr[-380:])
    obs = json.loads(run.stdout)
    result = decisions(obs, json.loads((out / "consensus.json").read_bytes()), i)
    return obs, result


def audit(out, records=None):
    with cf.ThreadPoolExecutor(2) as pool:
        rows = list(pool.map(lambda i: extract(out, i), range(7)))
    schedules = {}
    for obs, ds in rows:
        for e, d in ds.items():
            old = schedules.setdefault(e, d)
            for k in ("policy", "checkpoint", "scores", "samples", "rank"):
                need(old[k] == d[k], "replica disagreement")
            for r, s in d["slots"].items():
                need(old["slots"].setdefault(r, s) == s, "slot disagreement")
    need(schedules and max(map(int, schedules)) >= 3, "insufficient training epochs")
    if records is not None:
        expected = sorted(records, key=lambda x: x["version"])
        for i, (obs, _) in enumerate(rows):
            prefix = [x for x in expected if x["version"] <= obs["end"]]
            if i < 5:
                need(len(prefix) == len(expected), "replica behind")
            need(len(prefix) == len(obs["users"]), "unexpected native effects")
            for ref, tx in zip(prefix, obs["users"]):
                for key in (
                    "hash",
                    "version",
                    "args",
                    "function",
                    "sequence",
                    "success",
                    "gas",
                    "sender",
                ):
                    need(ref[key] == tx[key], ("receipt mismatch", i, ref["version"], key))
        txs = rows[0][0]["users"]
        put(out / "verified-users.json", txs)
    result = dict(
        schedules=schedules,
        relationships=[
            dict(
                seat=i, end=x["end"], epochs=list(s), users=len(x["users"]), blocks=len(x["blocks"])
            )
            for i, (x, s) in enumerate(rows)
        ],
    )
    put(out / "reconstruction.json", result)
    print(out.name, "certified", len(rows), "seats", len(schedules), "epochs")
    return result


if __name__ == "__main__":
    d = R / (R / sys.argv[1]).read_text().strip()
    audit(d, json.loads((d / "native.json").read_bytes()) if (d / "native.json").exists() else None)
