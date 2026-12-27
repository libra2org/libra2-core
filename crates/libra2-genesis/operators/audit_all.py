"""Always compare extracted evidence to offline replica databases before replay."""

from runtime import R, inspect, load
from check import mutations
import sys


def run(name=None):
    total = dict(
        deployments=0,
        native=0,
        databases=0,
        revisions=0,
        native_revisions=0,
        mutations=0,
        uses=0,
        unresolved=0,
    )
    folders = (
        [R / name] if name else sorted(f.parent for f in R.glob("op-*/proof.json"))
    )
    for d in folders:
        assert (
            d.parent.resolve() == R.resolve()
            and d.name.startswith("op-")
            and not d.is_symlink()
        )
        b = inspect(d)
        native = load(d / "deployment.json")["anchor"]["chain"] == 4
        total["deployments"] += 1
        total["native"] += int(native)
        total["databases"] += 7 * int(native)
        total["revisions"] += b["rev"]
        total["native_revisions"] += b["rev"] * int(native)
        total["uses"] += sum(int(j["applied"]) for j in b["jobs"])
        total["unresolved"] += sum(
            int(j["phase"].startswith("unknown_")) for j in b["jobs"]
        )
        if d.name.startswith(("op-primary-", "op-handoff-")):
            total["mutations"] += mutations(d)
        print(d.name, b["rev"], b["cash"], b["escrow"], flush=True)
    assert total["deployments"]
    print(total, flush=True)


if __name__ == "__main__":
    run(*sys.argv[1:])
