"""Build a self-contained read-only observatory with no access to keys or external services."""

from views import *


def build():
    records = []
    for d in runs():
        x = {
            k: read(d, k)
            for k in (
                "market",
                "audit",
                "native",
                "identities",
                "agreements",
                "queue",
                "checks",
                "recovery",
                "dialogs",
                "balances",
                "reconstruction",
                "events",
            )
        }
        x["name"] = d.name
        x["consensus"] = consensus(d)
        x["treasury"] = treasury(d)
        x["reconstruction"] = x["reconstruction"]["relationships"]
        records.append(x)
    data = dict(
        records=records,
        study=read(R, "economics"),
        ai=read(R, "intelligence"),
        surface=read(R, "surface"),
    )
    dest = R / "observatory.html"
    dest.write_text(
        (BASE / "index.html")
        .read_text()
        .replace(
            "/*DATA*/", json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
        )
    )
    print(dest)


if __name__ == "__main__":
    build()
