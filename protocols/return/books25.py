"""Books of every XXV deployment, from genesis supply to the last octa, and the return law read off the receipts.

Every receipt is verified with the pinned wallet. Every successful charter state is replayed by a second
reader. Every ``rejoin`` is compared with the state just before it: the same person, nothing refilled,
nobody else touched, every older grant dead. ``python books25.py <out.json> <run>...``
"""
import collections, hashlib, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent; V = Path(os.environ["V"])
for p in ("standard", "continuity"): sys.path.insert(0, str(HERE.parent / p))
from effects import check, proof, readproof
from channel import load
from roles import normalize
from audit22 import publication
from ledger22 import SUPPLY
from lab25 import SOURCES, naive

digest = lambda t: hashlib.sha256(t.encode()).hexdigest()
CHARTERS = {digest(SOURCES["exit"].read_text()): "exit", digest(SOURCES["return"].read_text()): "return", digest(naive(SOURCES["return"].read_text())): "naive"}
CARRIED = ("id", "controller", "successor", "generation", "gross", "open", "role", "confirmed")


def returned(before, after, root, deposit, charter):
    """One return: what was carried, what died, and that nobody else noticed."""
    b, a = ({p["id"]: p for p in m["people"]} for m in (before, after)); x, y = b[root], a[root]
    check(x["retired"] and not x["joined"] and x["approved"] and not y["retired"] and y["joined"] and len(a) == len(b), "return transition")
    check(all(x[k] == y[k] for k in CARRIED) and y["credit"] == x["credit"] + deposit, "identity")
    check(all(a[k] == b[k] for k in b if k != root) and before["jobs"] == after["jobs"] and before["covers"] == after["covers"] and before["escrow"] == after["escrow"], "someone else changed")
    touching = [g for g in before["grants"] if root in (g["root"], g["supplier"])]; alive = [g for g in after["grants"] if root in (g["root"], g["supplier"]) and not g["revoked"]]
    check(sum(g["accepted"] for g in before["grants"]) == sum(g["accepted"] for g in after["grants"]), "a consumed slot was refilled"); check(charter == "naive" or not alive, "an old grant survived")
    return dict(principal=root, role=x["role"], gross=x["gross"], generation=x["generation"], deposit=deposit, oldGrants=len(touching), killed=sum(not g["revoked"] for g in touching) - len(alive), survived=len(alive))


def spans(d, c):
    """Replay every interval proof a client kept, offline."""
    out = []
    for f in sorted(d.glob("*/spans/*.bcs")):
        a, b = f.stem.split("-")[:2]; p = subprocess.run([Path(os.environ["BIN"]) / "agent-wallet", "span-replay", d, c["pin"], c["waypoint"], c["addresses"]["publisher"], a, b, f], capture_output=True, timeout=120)
        check(p.returncode == 0, p.stderr.decode()[-200:]); x = json.loads(p.stdout); out.append(dict(client=f.parent.parent.name, **{k: x[k] for k in ("from", "to", "links", "writers", "complete")}))
    return out


def book(name):
    d, = (V / "runs" / name).glob("z-x-*"); c = load(d / "anchor.json"); pin, pub = c["pin"], c["addresses"]["publisher"]; charter = CHARTERS[c["source"]]; check(load(d / "pin.json") == pin and charter == c["charter"])
    users = load(d / "verified-users.json"); check(len(users) == len(list((d / "proofs").glob("*.bcs")))); check(all(x["users"] == len(users) for x in load(d / "reconstruction.json")["relationships"])); trace = load(d / "consensus.json"); check(trace["conflicts"] == 0)
    gas = tot = peak = 0; seq = collections.Counter(); market = None; aborts = []; returns = []; by = collections.defaultdict(list); paid = collections.Counter()
    for u in users:
        h = u["hash"][2:]
        if u["success"] and u["module"] == pub + "::lot":
            prior = market; v, market = proof(d, c, h, False); tot += 1; people = market["people"]
            check(market["escrow"] == sum(j["price"] for j in market["jobs"] if j["state"] < 4) and market["contingent"] == sum(x["ceiling"] for x in market["covers"] if x["closed"] == 0))
            check(market["reserve"] + market["bonds"] == 4000000 and market["reserve"] >= 3200000 and market["protected"] == 240000)
            check(market["vault"] == sum(p["credit"] for p in people) + market["escrow"] + market["contingent"] + sum(b["earned"] - b["drawn"] for b in market["bids"]), "vault")
            check(all(p["gross"] <= 1000000 for p in people) and sum(p["gross"] for p in people) <= 3000000); peak = max(peak, market["escrow"] + market["contingent"])
            if v["function"] == "rejoin": returns.append(dict(returned(prior, market, v["args"][1][2:], int.from_bytes(bytes.fromhex(v["args"][2]), "little"), charter), version=v["version"]))
        else:
            v = readproof(d, pin, c["waypoint"], h)
            if not v["success"]: aborts.append(dict(version=v["version"], function=v["function"], execution=v["execution"], gas=v["gas"]))
            elif v["function"] == "publish_package_txn": check(v["args"] == publication(d / "package.json", c["payload"]) and v["payer"] == pub)
            else: check(v["function"] == "transfer" and v["payer"] == c["addresses"]["seed"])
        check(v["payer"] == u["sender"] and v["sequence"] == seq[v["payer"]]); seq[v["payer"]] += 1; check(all(v[k] == u[k] for k in ("version", "gas", "success", "sequence", "module", "function", "args")))
        gas += v["gas"]; paid[v["payer"]] += v["gas"]
        if v["success"]: by[v["function"]].append(v["gas"])
    check(normalize(load(d / "final.json")) == market); cash = sum(load(d / "balances.json").values()); locked = sum(market[k] for k in ("vault", "bonds", "reserve", "protected")); check(cash + locked + gas == SUPPLY)
    tries = [json.loads(s) for s in (d / "attempts.ndjson").read_text().splitlines()]; want = {x["n"]: x["outcome"] for x in tries if x["event"] == "expect" and x["n"]}; got = {x["n"]: x["outcome"] for x in tries if x["event"] == "got" and x["n"]}; check(want == got, "an attempt differed from its prediction")
    names = {v: k for k, v in c["addresses"].items()}
    return dict(name=name, charter=charter, deployment=pin, users=len(users), twoReaders=tot, aborts=aborts, abortGas=sum(a["gas"] for a in aborts), gas=gas, officeGas=sum(paid[c["addresses"][o]] for o in ("registry", "steward")), balances=cash, locked=locked, supply=SUPPLY, peakExposure=peak,
                fees=market["fees"], jobs=len(market["jobs"]), paid=sum(j["state"] == 4 for j in market["jobs"]), refunded=sum(j["state"] == 5 for j in market["jobs"]), open=sum(j["state"] < 4 for j in market["jobs"]), predictions=len(want), returns=[dict(r, principal=names[r["principal"]]) for r in returns],
                spans=spans(d, c), meanGas={k: round(sum(v) / len(v)) for k, v in sorted(by.items())}, seats=7, rounds=trace["common"])


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool: rows = list(pool.map(book, sys.argv[2:]))
    for r in rows: print(json.dumps({k: r[k] for k in ("name", "charter", "users", "twoReaders", "gas", "paid", "open", "predictions")}), "returns", len(r["returns"]), "aborts", len(r["aborts"]), "spans", len(r["spans"]), flush=True)
    check(len({r["deployment"] for r in rows}) == len(rows)); Path(sys.argv[1]).write_text(json.dumps(rows, indent=1))
