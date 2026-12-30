"""Self-contained, offline, evidence-linked lifetime viewer."""

from audit15 import *


def build():
    data = dict(
        trials=load(R / "audit.json"),
        models=load(R / "intelligence.json"),
        econ=load(R / "economics.json"),
    )
    for t in data["trials"]:
        d = R / t["name"]
        t["roles"] = load(d / "config.json")["addresses"]
        t["references"] = [str(p.relative_to(R)) for p in records(d)]
        t["future"] = load(d / "archive/client2/m-future.json")["context"]
    html = (
        (HERE / "index.html")
        .read_text()
        .replace("/*DATA*/", dump(data).decode().replace("<", "\\u003c"))
    )
    (R / "observatory.html").write_text(html)


if __name__ == "__main__":
    build()
