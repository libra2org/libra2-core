"""Public-only operator handoff and conservative memory-loss policy."""

from packets import *
import argparse


def permissions(available):
    allowed = ["inspect", "retrieve proofs"]
    if {"constitution", "finance", "verification"} <= available:
        allowed += ["reconcile", "relay finalized obligations"]
        if "operations" in available:
            allowed += ["resume authorized work"]
            if "commerce" in available:
                allowed += ["evaluate new demand"]
    return allowed


def export(d):
    c = load(d / "config.json")
    require(c["pin"] == load(d / "pin.json") and c["charter"] == digest(c["rules"]))
    require(
        c["addresses"] == c["rules"]["addresses"] and c["keys"] == c["rules"]["keys"]
    )
    groups = dict(
        managers=ROLES[:1] + ROLES[3:7],
        council=ROLES[1:3],
        clients=ROLES[7:10],
        suppliers=ROLES[10:13],
        review=ROLES[13:16],
        recovery=ROLES[16:],
        observer=["observer"],
        validators=["seat" + str(i) for i in range(7)],
    )
    return dict(
        profile=VERSION,
        pin=c["pin"],
        anchor=c["waypoint"],
        charter=c["charter"],
        groups=groups,
        accounts=c["addresses"],
        channels=c["keys"],
        qualified=False,
        requirements=[
            "private authenticated links",
            "dedicated role key stores",
            "independent time and trust anchor",
            "physical and administrative attestations",
            "cold proof mirror",
        ],
    )


def check(template, claims):
    # Validate topology before seeking independent verification of each claim.
    require(set(claims) == {n for ns in template["groups"].values() for n in ns})
    for field in ("host", "admin", "custody"):
        values = []
        for n, row in claims.items():
            require(
                set(row) == {"host", "admin", "custody", "pin"}
                and row["pin"] == template["pin"]
            )
            require(isinstance(row[field], str) and row[field].strip())
            values.append(row[field])
        require(len(set(values)) == len(values), "shared " + field)
    return "Distinct declarations only. Physical and administrative evidence still required."


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("evidence", type=Path)
    cli.add_argument("--claims", type=Path)
    args = cli.parse_args()
    plan = export(args.evidence)
    print(check(plan, load(args.claims)) if args.claims else json.dumps(plan, indent=2))
