"""Per-deployment books for XXIV runs. Every receipt verified with the pinned wallet; every successful
workshop state replayed by a second reader; supply reconciled to liquid balances, vault, bonds, reserve,
protected amount and gas. Aborted receipts are counted with their gas. ``python books24.py <out.json> <run>...``"""
import sys, json, os, hashlib, collections
from pathlib import Path

V = Path(os.environ["V"]); K = Path(os.environ["K"])
sys.path.insert(0, str(K / "protocols/standard")); sys.path.insert(0, str(K / "protocols/continuity"))
from effects import check, proof, readproof
from channel import load
from roles import normalize
from audit22 import publication
from ledger22 import SUPPLY

SOURCES = {hashlib.sha256((K / "protocols/exit/workshop/sources/exit.move").read_bytes()).hexdigest(): "exit",
           hashlib.sha256((K / "protocols/continuity/workshop/sources/industry.move").read_bytes()).hexdigest(): "reference"}



def consensus(d):
    if (d / "consensus.json").exists():
        return load(d / "consensus.json")
    # An hour run exports its trace in verified pages (window.py) instead of one file.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from window import verify_pages
    return json.loads(verify_pages(d / "trace", load(d / "manifest.json")["trace"]))

def book(name):
    d, = (V / "runs" / name).glob("z-x-*")
    c = load(d / "anchor.json"); pin = c["pin"]; pub = c["addresses"]["publisher"]
    check(load(d / "pin.json") == pin)
    charter = SOURCES[c["source"]]
    users = load(d / "verified-users.json")
    check(len(users) == len(list((d / "proofs").glob("*.bcs"))))
    check(all(x["users"] == len(users) for x in load(d / "reconstruction.json")["relationships"]))
    check(consensus(d)["conflicts"] == 0)
    fees = tot = attempts = abortGas = 0; seq = collections.Counter(); market = None; peak = 0; aborts = []
    for u in users:
        h = u["hash"][2:]
        if u["success"] and u["module"] == pub + "::lot":
            v, market = proof(d, c, h, False); tot += 1
            check(market["escrow"] == sum(j["price"] for j in market["jobs"] if j["state"] < 4))
            check(market["contingent"] == sum(x["ceiling"] for x in market["covers"] if x["closed"] == 0))
            check(market["reserve"] + market["bonds"] == 4000000 and market["reserve"] >= 3200000 and market["protected"] == 240000)
            check(all(p["gross"] <= 1000000 for p in market["people"]) and sum(p["gross"] for p in market["people"]) <= 3000000)
            peak = max(peak, market["escrow"] + market["contingent"])
        else:
            v = readproof(d, pin, c["waypoint"], h)
            if not v["success"]:
                attempts += 1; abortGas += v["gas"]; aborts.append(dict(version=v["version"], function=v["function"], execution=v.get("execution"), gas=v["gas"]))
            elif v["function"] == "publish_package_txn":
                check(v["args"] == publication(d / "package.json", c["payload"]) and v["payer"] == pub)
            else:
                check(v["function"] == "transfer" and v["payer"] == c["addresses"]["seed"])
        check(v["payer"] == u["sender"] and v["sequence"] == seq[v["payer"]])
        seq[v["payer"]] += 1
        check(all(v[k] == u[k] for k in ("version", "gas", "success", "sequence", "module", "function", "args")))
        fees += v["gas"]
    check(normalize(load(d / "final.json")) == market)
    cash = sum(load(d / "balances.json").values())
    locked = sum(market[k] for k in ["vault", "bonds", "reserve", "protected"])
    check(cash + locked + fees == SUPPLY)
    undrawn = sum(b["earned"] - b["drawn"] for b in market["bids"])
    retired = [p["id"] for p in market["people"] if p.get("retired")]
    live_grants = [g for g in market["grants"] if g["accepted"] and not g["revoked"]]
    return dict(name=name, charter=charter, deployment=pin, users=len(users), twoReaders=tot, includedAborts=attempts, abortGas=abortGas, aborts=aborts,
                gas=fees, balances=cash, vaultAndReserves=locked, supply=SUPPLY, escrowSubset=market["escrow"], contingentSubset=market["contingent"],
                peakExposure=peak, feesCollected=market["fees"], jobs=len(market["jobs"]), closed=sum(j["state"] >= 4 for j in market["jobs"]),
                openAtShutdown=sum(j["state"] < 4 for j in market["jobs"]), undrawnAwards=undrawn, retired=len(retired), liveGrants=len(live_grants),
                canStillAct=sorted({g["agent"] for g in live_grants}), unresolvedBounds=[g["limit"] - g["used"] for g in live_grants])


if __name__ == "__main__":
    out = Path(sys.argv[1]); rows = []
    for n in sys.argv[2:]:
        r = book(n); print(json.dumps({k: r[k] for k in ("name", "charter", "users", "twoReaders", "includedAborts", "gas", "openAtShutdown", "liveGrants")}), flush=True); rows.append(r)
    check(len({r["deployment"] for r in rows}) == len(rows))
    with out.open("x") as f:
        json.dump(rows, f, indent=1)
