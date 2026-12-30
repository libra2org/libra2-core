"""Projections from the audited campaigns. Times use the experiment host clock."""

from audit14 import *


def consensus(d):
    data = read(d, "consensus")
    require(data["conflicts"] == 0)
    txs = read(d, "native")
    groups = collections.defaultdict(list)
    for t in txs:
        groups[t["role"]].append(t["ms"])
    rounds = data["rounds"]
    pulls = data["pulls"]
    return dict(
        peakSampleKiB={
            i: max(
                (
                    t.get("validatorSamples", {}).get(str(i), {}).get("rssKiB", 0)
                    for t in txs
                ),
                default=0,
            )
            or None
            for i in range(7)
        },
        common=data["common"],
        conflicts=data["conflicts"],
        rounds=len(rounds),
        timeoutRounds=sum(any(x[1] for x in r["replicas"].values()) for r in rounds),
        proposalPullUs=distribution(p[3] for p in pulls) if pulls else None,
        stockPullUs=distribution(p[2] for p in pulls) if pulls else None,
        bySender={k: distribution(v) for k, v in groups.items()},
        exposureOctaMs=sum(
            (
                read(d, "agreements")[t["args"][1][2:]]["rate"]
                * read(d, "agreements")[t["args"][1][2:]]["pieces"]
                + 80000
            )
            * t["ms"]
            for t in txs
            if t["function"] == "settle" and t["success"]
        ),
        outage=read(d, "outage"),
        examples=rounds[-5:],
    )


def treasury(d):
    m = read(d, "market")
    decision = read(d, "wallet")
    rows = []
    for i, w in enumerate(m["wallets"]):
        jobs = [j for j in m["jobs"] if j["wallet"] == i and j["escrow"]]
        rows.append(
            dict(
                wallet=i,
                **w,
                supplierExposure=sum(j["count"] * j["rate"] for j in jobs),
                reviewExposure=60000 * len(jobs),
                adminExposure=20000 * len(jobs),
                unresolved=sum(j["escrow"] for j in jobs if j["stage"] == 8),
                restrictedLots=[j["lot"] for j in jobs],
                free=max(0, w["cash"] - w["reserve"])
            )
        )
    return dict(
        treasuries=rows, preflight=decision, realized=read(d, "audit")["income"]
    )


def view(d, mode):
    m = read(d, "market")
    if mode == "consensus":
        return consensus(d)
    if mode == "inventory":
        return dict(stock=m["stock"], **read(d, "audit")["material"])
    if mode == "wallet":
        return treasury(d)
    if mode == "commitments":
        return m["jobs"]
    if mode == "verification":
        return read(d, "checks")
    if mode == "disappearance":
        return dict(
            job=m["jobs"][0], recovery=read(d, "recovery"), queue=read(d, "queue")
        )
    if mode == "disputes":
        return [j for j in m["jobs"] if j["stage"] in (6, 7, 8, 9)]
    if mode == "interoperability":
        return read(d, "audit")["pairs"]
    raise ValueError(mode)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "break-even":
        print(collections.Counter(row[-2] for row in read(R, "surface")))
    else:
        for d in runs():
            print(d.name, json.dumps(view(d, mode)))
