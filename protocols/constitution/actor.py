"""Disposable local signer for a bounded laboratory fault schedule."""

import json
from pathlib import Path
import sys
import time

from cases import plan

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stranger"))
from channel import load, require, save
import native19


def run(label):
    c = load("local.json")
    cases = plan(c)
    item = cases[label]
    name = c["type"]
    require(name == item["who"])
    native19.OPS[name] = sorted({x["fn"] for x in cases.values() if x["who"] == name})
    wallet = native19.Wallet(c, c["addresses"]["publisher"], c["apis"])
    require(wallet.addr == c["addresses"][name])
    q = dict(pin=c["pin"], op=item["fn"], args=[c["pin"], *item["args"]], lost=False)
    # Refuse to originate another transaction after uncertain execution.
    with Path("used-" + label).open("x") as f:
        f.write(c["pin"])
    save("authorized.json", q)
    h, success = wallet.submit(q, allow_abort=bool(item["abort"]))
    require(success == (item["abort"] == 0), label)
    receipt = native19.readproof(Path.cwd(), c["pin"], c["waypoint"], h)
    return dict(
        label=label,
        hash="0x" + h,
        version=receipt["version"],
        execution=receipt["execution"],
        success=success,
    )


def ready(case, market, now):
    # Only the two pre-authorized claims can trigger a transaction.
    matches = [j for j in market["jobs"] if native19.short(j["id"]) == case["args"][0]]
    require(len(matches) == 1 and not case["abort"])
    job = matches[0]
    if case["fn"] == "refund":
        return int(job["state"]) == 1 and now > int(job["expires"])
    require(case["fn"] == "resolve")
    return int(job["state"]) == 2 and now >= int(job["review"])


def watch():
    """An isolated keeper can finish both claims without another driver call.

    REST schedules a bounded attempt only. Move enforces time, result and
    recipient. Rust verifies each finalized result before the next attempt.
    """
    c = load("local.json")
    require(c["type"] == "relay" and len(set(c["apis"])) == 2)
    path = (
        "/accounts/0x"
        + c["addresses"]["publisher"]
        + "/resource/0x"
        + c["addresses"]["publisher"]
        + "::lot::Market"
    )
    cases = plan(c)
    stop = time.monotonic() + 165
    completed = []
    for label in ("no-parties", "timeout"):
        while time.monotonic() < stop:
            try:
                observed = []
                for api in c["apis"]:
                    info = native19.get(api)
                    market = native19.get(api, path)["data"]
                    require(
                        info["chain_id"] == 4
                        and native19.short(market["pin"]) == c["pin"]
                    )
                    observed.append(
                        ready(
                            cases[label],
                            market,
                            int(info["ledger_timestamp"]) // 1000000,
                        )
                    )
                if all(observed):
                    break
            except OSError:
                pass
            time.sleep(0.7)
        else:
            raise TimeoutError(label)
        completed.append(run(label))
    return completed


if __name__ == "__main__":
    label = sys.argv[1]
    print(json.dumps(watch() if label == "watch" else run(label)))
