"""Bounded private long-run trace export, separate from the 4 MB mailbox."""

import hashlib, json, os, re, shutil, sys
from pathlib import Path
from effects import check, readproof
from lab22 import audit, save, load, V
from audit22 import replay


def write(path, data):
    raw = json.dumps(data, separators=(",", ":")).encode()
    check(len(raw) < 32 * 1024**2)
    with path.open("xb") as f:
        f.write(raw)


def trace(private, out):
    rounds = {}
    snap = {}
    pulls = []
    for seat in range(7):
        path = private / f"v{seat}.log"
        check(path.stat().st_size < 2**30)
        with path.open(errors="replace") as lines:
            for line in lines:
                if "ABFT_" not in line:
                    continue
                a = re.search(
                    r"ABFT_ROUND epoch=(\d+) round=(\d+) proposer=(\w+) timeout=(\w+)",
                    line,
                )
                if a:
                    e, n, addr, timeout = a.groups()
                    slot = rounds.setdefault((int(e), int(n)), {})
                    check(
                        slot.setdefault(str(seat), [addr, timeout == "true"])[0] == addr
                    )
                b = re.search(
                    r"ABFT_V1 epoch=(\d+) mode=(\w+) checkpoint=(\d+) rank=(\[.*?\]) history=(\[.*?\]) seats=(\[.*?\]) inference_us=(\d+)",
                    line,
                )
                if b:
                    epoch, mode, cp, rank, history, seats, us = b.groups()
                    snap.setdefault(epoch, {})[str(seat)] = dict(
                        mode=mode,
                        checkpoint=int(cp),
                        rank=json.loads(rank),
                        sample=json.loads(history.replace("(", "[").replace(")", "]")),
                        seats=seats,
                        inference_us=int(us),
                    )
                c = re.search(
                    r"ABFT_PULL round=(\d+) stock_us=(\d+) selected_us=(\d+) empty=(\w+)",
                    line,
                )
                if c:
                    n, t, s, empty = c.groups()
                    pulls.append([seat, int(n), int(t), int(s), empty == "true"])
    rows = [dict(epoch=e, round=n, replicas=v) for (e, n), v in sorted(rounds.items())]
    data = dict(
        rounds=rows,
        snapshots=snap,
        pulls=pulls,
        conflicts=sum(len(set(x[0] for x in r.values())) != 1 for r in rounds.values()),
        common=sum(len(r) == 7 for r in rounds.values()),
    )
    check(data["common"] and not data["conflicts"])
    write(out / "consensus.json", data)
    return data


def rebuild(source, dest):
    check(not dest.exists())
    (src,) = source.glob("z-x-e2p1c1-*")
    priv = V / "private" / src.name
    plan = load(source / "window.json")
    check(
        hashlib.sha256((source / "window.json").read_bytes()).hexdigest()
        == (source / "freeze.sha256").read_text().split()[0]
    )
    shutil.copytree(source, dest)
    out = dest / src.name
    c = load(out / "anchor.json")
    check(
        not (V / "active" / src.name).exists()
        and load(out / "endurance.json")["seconds"] >= 3600
    )
    data = trace(priv, out)
    rows = []
    for p in (out / "proofs").glob("*.bcs"):
        x = readproof(out, c["pin"], c["waypoint"], p.stem)
        rows.append(
            dict(
                hash="0x" + p.stem,
                sender=x["payer"],
                **{
                    k: x[k]
                    for k in [
                        "sequence",
                        "version",
                        "args",
                        "function",
                        "gas",
                        "success",
                    ]
                },
            )
        )
    audit(out, sorted(rows, key=lambda r: r["version"]))
    for f in priv.glob("person-*"):
        for kind in ("business", "record"):
            p = f / (kind + ".ndjson")
            if p.exists():
                shutil.copyfile(p, out / (f.name[7:] + "-" + kind + ".ndjson"))
    write(out / "reveal.json", dict(seed=plan["seed"]))
    (dest / "trial").write_text(src.name + "\n")
    result = replay(out, V / "blst.dylib")
    write(dest / "report.json", result)
    print(
        json.dumps(
            {
                k: result[k]
                for k in [
                    "users",
                    "epochs",
                    "paid",
                    "refunds",
                    "gas",
                    "conflicts",
                    "supply",
                    "escrow",
                ]
            }
        )
    )


if __name__ == "__main__":
    rebuild(*map(Path, sys.argv[1:]))
