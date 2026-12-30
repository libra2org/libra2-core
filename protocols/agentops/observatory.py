"""Offline evidence, public role names and aggregate measurements only."""

from views import *

docs = []
for d in runs():
    doc = load(d / "audit.json")
    events, _, _ = trace(d, load(d / "config.json"))
    doc["actions"] = [
        e
        for e in events
        if e["type"]
        in (
            "authorized",
            "replacement",
            "restricted",
            "recovered-sale",
            "resolved",
            "new-demand",
        )
    ]
    doc["name"] = d.name
    docs.append(doc)
data = dict(
    runs=docs,
    econ=load(R / "economics.json"),
    info=load(R / "information.json"),
    perf=measures(docs),
    rep=load(R / "replication.json"),
)
s = (
    (HERE / "index.html")
    .read_text()
    .replace(
        "/*DATA*/", json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    )
)
(R / "observatory.html").write_text(s)
