from research import *

arg = sys.argv[1]
rows = data()


def one(x):
    orders = x["orders"]
    return dict(
        mesh=[q["graph"]["stages"] for q in orders],
        capabilities=orders[0]["graph"]["plans"],
        production=[q["artifact"]["schedule"] for q in orders],
        negotiation=[q["graph"]["quotes"] for q in orders],
        treasury=x["final"],
        compensation=dict(gross=x["earnings"], gas=x["burn"], net=x["margin"]),
        challenge=x["abort"],
        batch=[
            {k: q[k] for k in ("n", "batch", "gas", "wait", "releases")} for q in orders
        ],
        recovery=[
            q for q in x["ledger"] if q["op"] in ["replace", "resolve", "correct"]
        ],
        interoperability=[q["languages"] for q in orders],
        consensus=x["partition"],
    )[arg]


if arg == "performance":
    print(json.dumps(perf(rows), indent=2))
elif arg == "break-even":
    print(json.dumps([[q["graph"]["maxPremium"] for q in a["orders"]] for a in rows]))
else:
    print(json.dumps(list(map(one, rows)), indent=2))
