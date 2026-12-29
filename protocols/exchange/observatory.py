"""Offline, redacted projection. No fetches, signing interfaces or private messages."""

from accounting import *


def build(d):
    orders = {}
    replay(d, orders)
    rows = []
    for t in load(d, "trades"):
        o = orders[t["id"]]
        rows.append(
            dict(
                **t,
                items=o["job"]["items"],
                bars=o["bins"],
                reserve=o["ticket"]["amount"],
                income=o["reinvested"],
                proof=o["proof"][:12],
                terms=o["terms"][:12],
                delivery=o["artifact"][:12]
            )
        )
    data = dict(
        rows=rows,
        a=load(d, "accounting"),
        c=load(d, "controls"),
        q=load(d, "quorum"),
        e=load(R, "economics")["estimates"],
        skills=load(d, "previews"),
    )
    html = Path(__file__).with_name("index.html").read_text()
    target = R / "observatory.html"
    target.write_text(
        html.replace("__STUDY__", json.dumps(data, ensure_ascii=True).replace("<", "\\u003c"))
    )
    print("Offline replay", target)


if __name__ == "__main__":
    build(run_dir())
