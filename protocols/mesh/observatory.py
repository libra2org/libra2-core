"""Embed public projections only. Keep transaction and deployment links local."""

from research import *

items = []
for d, a in zip(runs(), data()):
    a.pop("states")
    a["file"] = d.name
    for o in a["orders"]:
        o["artifact"].pop("g")
    items.append(a)
payload = dict(
    trials=items,
    roles=ROLES,
    ai=load(R / "intelligence.json")["results"],
    econ=load(R / "economics.json"),
)
html = (
    (HERE / "index.html")
    .read_text()
    .replace(
        "/*payload*/",
        json.dumps(payload, separators=(",", ":")).replace("<", r"\u003c"),
    )
)
with (R / "observatory.html").open("x") as out:
    out.write(html)
