"""Read local results without contacting a validator or changing a study."""

from research import *
from treasury import calendar


def getview(name, a):
    if name == "treasury":
        return [calendar(m) for m in a["stages"]]
    if name == "market":
        return a["opportunities"]
    if name == "demand":
        return [
            dict(i=q["i"], need=q["need"], forecast=q["forecast"], actual=q["actual"])
            for q in a["opportunities"]
        ]
    if name == "pricing":
        return a["prices"]
    if name == "reservations":
        return dict(
            options=[r for r in a["orders"] if r["kind"] == 2],
            cancelled=a["cancellations"],
        )
    if name == "concurrency":
        return [
            dict(
                tick=m["tick"], period=m["period"], active=m["active"], lanes=m["busy"]
            )
            for m in a["stages"]
        ]
    if name == "admission":
        return dict(
            sold=[
                r for r in a["sales"] if r["seller"] == "entrant" and 9 <= r["i"] < 54
            ],
            grant=[m["version"] for m in a["stages"] if m["op"] == "admit"],
        )
    if name == "interoperability":
        return a["pairs"]
    if name == "consensus":
        return a["partition"]
    raise ValueError(name)


if __name__ == "__main__":
    v = sys.argv[1].removeprefix("v180-")
    audits = [load(d / "audit.json") for d in runs()]
    if v == "forecast":
        data = load(R / "intelligence.json")["scores"]
    elif v == "renewal":
        data = market(audits)
    elif v == "performance":
        data = performance(audits)
    elif v == "break-even":
        t = load(R / "trust.json")
        data = dict(
            highest=t["highest"],
            paid=t["premiums"],
            fullyLoadedFloor=None,
            replicaLoss=load(R / "replication.json")["replicated"]["final"]["escrow"],
            qualified=False,
        )
    else:
        data = [getview(v, a) for a in audits]
    print(json.dumps(data))
