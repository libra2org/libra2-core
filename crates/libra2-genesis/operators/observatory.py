"""Local read-only view of previously audited commitments, with a reduced data export."""

import json, os, hashlib
from pathlib import Path
from check import audit, load

R = Path(os.environ["R"])


def sample():
    matched = {}
    for mark in sorted(R.glob("regime-blind0-*.done")):
        path = R / load(mark)["name"]
        assert path.parent == R
        audit(path)
        windows = load(path / "windows.json")
        matched[windows[0]["kind"] + "-" + windows[0]["policy"]] = windows
    if len(matched) != 9:
        return None
    # A fixed, visible selection rule in the window with planner failure.
    w = matched["native-fixed"][1]
    candidates = [
        i
        for i, (fail, common, _) in w["realized"].items()
        if fail and not common and i in w["completion"]
    ]
    key = min(candidates, key=int) if candidates else "10"
    result = []
    for label, frames in matched.items():
        f = frames[1]
        assert f["arrivals"] == w["arrivals"]
        t = next((t for t in f["proposal"]["terms"] if t[0] == int(key)), None)
        result.append(
            [
                label,
                t[8] if t else None,
                round(f["completion"][key], 3) if key in f["completion"] else None,
                round(f["assessment"]["value"] / 10, 3),
            ]
        )
    return [int(key), result]


def collect():
    path = next(iter(sorted(R.glob("op-handoff-*/decision.json"), reverse=True)), None)
    if not path:
        raise SystemExit("Run demo first")
    d = path.parent
    audit(d)
    proof = load(d / "proof.json")[0]["events"]
    order = load(path)["plan"]["terms"][0]
    stamps = load(d / "events.json")
    stopped = next(
        x["seconds"]
        for x in stamps
        if x["event"] == "stopped" and x["process"] == "planner"
    )
    restart = next(x["seconds"] for x in stamps if x["event"] == "reconstructed")
    receipt = hashlib.sha256((d / "consumer.json").read_bytes()).hexdigest()[:16]
    frames = []
    for e in proof:
        b = e["book"]
        j = b["jobs"][0] if b["jobs"] else {}
        stamp = next(
            x["seconds"]
            for x in stamps
            if x["event"] == "final" and x["revision"] == b["rev"]
        )
        frame = dict(
            rev=b["rev"],
            tick=b["tick"],
            name=e["packet"][0][4],
            cash=b["cash"],
            esc=b["escrow"],
            phase=j.get("phase", "free"),
            used=j.get("applied", False),
            hash=e["hash"][:14],
            time=stamp,
        )
        frames.append(frame)
        if frame["name"] == "cut":
            frames.extend(
                [
                    dict(frame, name="loss", time=stopped),
                    dict(frame, name="restore", time=restart),
                ]
            )
    return dict(
        frames=frames,
        terms=order,
        receipt=receipt,
        sample=sample(),
        economy=(
            load(R / "economy.json")["regime"]
            if (R / "economy.json").exists()
            else None
        ),
    )


if __name__ == "__main__":
    data = json.dumps(collect(), separators=(",", ":")).replace("<", r"\u003c")
    page = (
        Path(__file__)
        .with_name("viewer.html")
        .read_text()
        .replace("/*EVIDENCE*/null", data)
    )
    out = R / "observatory.html"
    out.write_text(page)
    print(out)
