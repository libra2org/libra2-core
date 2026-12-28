"""Offline candidate only. Reject malformed host claims even in software mode."""

import json
from pathlib import Path
from policies import verify
from check import digest


def check(profile):
    assert (
        profile["enabled"] is False
        and profile["threshold"] == 5
        and profile["seats"] == 7
    )
    assert 1 <= len(profile["validators"]) <= 2
    assert len(set(profile["validators"])) == len(profile["validators"])
    assert all(0 <= n < 7 for n in profile["validators"])
    assert profile["trust"] == "UNQUALIFIED" and profile["transport"] == "none"
    assert len(bytes.fromhex(profile["policy_source_sha256"])) == 32


if __name__ == "__main__":
    parent = Path(__file__).parent
    if (parent / "profile.json").exists():
        profile = json.loads((parent / "profile.json").read_text())
        check(profile)
        for changes in (
            {"threshold": 4},
            {"enabled": True},
            {"validators": [1, 1]},
            {"trust": "independent"},
        ):
            try:
                check({**profile, **changes})
            except AssertionError:
                pass
            else:
                raise AssertionError("admitted without root")
    j = [{"id": "0", "value": 32, "offers": {"D": [1, 8]}}]
    assert verify(j, {"D": 1}, 1, {"0": "D"}, {"0"}) == 1
    for bad in (
        {"0": "C"},
        {},
        {"0": ""},
        {"0": "D", "1": "D"},
        {"0": "E"},
        {"0": "mint"},
    ):
        try:
            verify(j, {"D": 1}, 1, bad, {"0"})
        except ValueError:
            pass
        else:
            raise AssertionError("unauthorized proposal")
    print("PASS offline bounded host profile", digest("challenge", j).hex())
