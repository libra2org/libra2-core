"""Emit operator checklists and reject inconsistent qualification inventories. No provisioning."""

import os, json
from pathlib import Path


def verify(hosts):
    assert len(hosts) == 4 and len(set(h["host"] for h in hosts)) == 4
    seats = [i for h in hosts for i in h["seats"]]
    assert sorted(seats) == list(range(7))
    assert all(
        1 <= len(h["seats"]) <= 2 and len(seats) - len(h["seats"]) >= 5 for h in hosts
    )
    assert all(
        len({s[k] for h in hosts for s in h["resources"]}) == 7
        for k in ["custody", "state", "safety"]
    )
    for h in hosts:
        assert h["seats"] == [s["seat"] for s in h["resources"]]
        assert h["power"] == 10 * len(h["seats"])


def emit(directory):
    directory.mkdir(exist_ok=True)
    hosts = []
    for index, seats in enumerate([[0, 1], [2, 3], [4, 5], [6]]):
        name = "host-" + str(index)
        host = dict(
            host=name,
            seats=seats,
            power=len(seats) * 10,
            resources=[
                dict(
                    seat=s,
                    custody=f"local-signer-{s}",
                    state=f"local-store-{s}",
                    safety=f"local-safety-{s}",
                )
                for s in seats
            ],
            qualification="BLOCKED",
            dependencies={
                k: None
                for k in [
                    "physical_host",
                    "administrator",
                    "power",
                    "network",
                    "software",
                    "issuer",
                    "storage",
                ]
            },
        )
        hosts.append(host)
        (directory / (name + ".md")).write_text(
            f"""# {name} qualification checklist

Reserved validator seats {', '.join(map(str,seats))} with {host['power']} total voting power. Loss leaves {7-len(seats)} validators. This template grants no deployment permission.

1. Record the actual independent machine, storage, power circuit, network path, administrators, issuer and software measurement. Verify the build, genesis, validator roster, charter and waypoint through an independent channel.
2. Create a separate OS principal, restricted network endpoints, encrypted state volume and durable Safety Rules store per seat. Generate each consensus and network key locally. Export public identities only. Deny access by other seats, agents, coordinators and observers.
3. Enroll the public identities once through an authorized genesis ceremony. Inspect all seven equal powers, threshold 47 of 70, private peer allowlist and monotonic signing history before startup. Acknowledge the shared binary and common issuer as correlated failure risks.
4. Verify pinned ledger and transaction certificates on all hosts. In a separate authorized drill, withdraw this group during escrow. Record versions, refund, certified state roots and quorum progress from the remaining hosts.
5. Fence failed instances. Rejoin from verified state only after comparing the durable signing high water mark with the certified tip. If custody or safety history is lost, keep the seat offline pending authorized replacement. Never transfer a signing secret, clone a seat or reset its safety record.
6. Stop only this host's registered services. Confirm listeners closed, seal local custody, retain public proofs and record the last certified versions. Report common infrastructure failure modes before qualifying independent operation.
"""
        )
    verify(hosts)
    (directory / "inventory.json").write_text(json.dumps(hosts, indent=2))
    try:
        verify([hosts[0], *hosts[:3]])
    except AssertionError:
        pass
    else:
        raise AssertionError("duplicate host")
    print("PASS simulated allocation, duplicate rejected. Physical evidence BLOCKED")


if __name__ == "__main__":
    emit(Path(os.environ["R"]) / "hosts")
