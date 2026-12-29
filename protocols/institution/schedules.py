"""Independent all-seat proof extraction for the scheduled-policy cells."""

from replay import audit, R, put, json, need


def check():
    summary = {}
    for row in json.loads((R / "factorial.json").read_bytes())["rows"]:
        if row["failed"] or row["mode"].startswith("e0") or row["mode"] == "rotation":
            continue
        d = R / row["folder"]
        try:
            result = audit(d)
            summary[d.name] = dict(
                verified=True,
                epochs=len(result["schedules"]),
                decisions=sum(len(v["slots"]) for v in result["schedules"].values()),
            )
        except Exception as e:
            summary[d.name] = dict(verified=False, error=str(e)[:300])
        put(R / "checked.json", summary)
    need(
        summary and all(r["verified"] for r in summary.values()),
        "incomplete independent reconstruction",
    )


if __name__ == "__main__":
    check()
