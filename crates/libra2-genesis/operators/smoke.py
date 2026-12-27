"""Synthetic signed journal for CI. No lab, network, or validator dependencies."""

import json, tempfile
from pathlib import Path
from nacl.signing import SigningKey
from allocation import plan
from check import audit, digest, initial, mutations, replay
from responder import recommend


def test(folder):
    def save(name, obj):
        (folder / (name + ".json")).write_text(json.dumps(obj))

    keys = [SigningKey.generate() for _ in range(11)]
    public = [list(bytes(k.verify_key)) for k in keys]
    charter = dict(
        founders=[
            dict(roles=[public[i], public[3 + i], public[8 + i]]) for i in range(3)
        ],
        gate=public[6],
        issuer=public[7],
    )
    cfg = dict(
        anchor=dict(
            chain=0, mechanism="direct", charter=list(digest("charter", charter))
        ),
        charter=charter,
    )
    net = digest("deployment", cfg["anchor"]).hex()
    save("deployment", cfg)
    save("pin", net)
    jobs = [[0, 32, 60, 5, [0, 1], 8]]
    offers = [[[0, 3, [0, 1]]], [[0, 1, [0, 1]]]]
    terms = plan(0, jobs, offers, [0] * 4, "learn")["terms"]
    assert terms[0][8:] == [1, 2]
    assert plan(0, [[0, 32, 60, 99, [0, 1], 8]], offers, [0] * 4, "learn")["terms"][0][
        8:
    ] == [0, 0]
    b = initial(cfg)
    events = []
    effects = {"plant": [], "consumer": []}

    def sign(i, tag, row):
        return keys[i].sign(digest(tag, row)).signature.hex()

    for op, roles, effect in (
        [("open", [0, 1, 2], None), ("reserve", [0, 1, 2], None), ("cut", [3], "cut")]
        + [("tick", [3], None)] * 3
        + [("handoff", [3], "fence"), ("finish_C", [3, 5], "C"), ("apply", [6], "use")]
    ):
        cmd = [
            net,
            100,
            [0] * 3,
            b["tick"],
            op,
            [] if op in ("open", "tick") else terms,
            "live" if op == "open" else "",
        ]
        pkt = [cmd, [sign(i, "intent", cmd) for i in roles], 2]
        if op == "handoff":
            assert recommend([b["rev"], b["tick"], [[0, "primary", 3]]])[1] == [[0, op]]
        if effect:
            row = [net, effect, terms[0], b["tick"]]
            effects["consumer" if effect == "use" else "plant"].append(
                [row, sign(roles[0], "effect", row)]
            )
        b = replay(b, pkt, 1, net)
        events.append(
            dict(
                version=b["rev"],
                revision=b["rev"],
                hash=digest("packet", pkt).hex(),
                packet=pkt,
                time_us=1,
                book=b,
                cash=b["cash"],
                escrow=b["escrow"],
            )
        )
    save("proof", [dict(anchor=cfg["anchor"], events=events, terminal=b)])
    for key, rows in effects.items():
        save(key, rows)
    assert audit(folder)["cash"] == [237, 30, 33] and b["escrow"] == 0
    assert mutations(folder) == 10
    for bad in [[], effects["consumer"] * 2]:
        save("consumer", bad)
        try:
            audit(folder)
        except AssertionError:
            continue
        raise AssertionError("accepted missing or duplicate use")
    print(
        "One signed substitution, nine transitions and twelve rejection checks passed"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as name:
        test(Path(name))
