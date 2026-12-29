"""Loss of the planner, directory, gateway and two seats during a real payment."""

import json
import sys
from contextlib import ExitStack
from pathlib import Path

import federation as f
from conformance import denied, service

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sovereign"))
from audit import review
from vanish import Market, put, wallet


class IndependentMarket(Market):
    live = 7

    def exchange(self, role, op, *args):
        # Change-envelope persists the signed retry before first transmission.
        # Only allow retransmission of those bytes on a transport interruption.
        try:
            return super().exchange(role, op, *args)
        except ValueError as err:
            if (role, op) != ("wallet", "retry") or "connection closed" not in str(err):
                raise
            self.log("transport interrupted", id=args[0])
            return super().exchange(role, op, *args)

    def connect(self):
        super().connect()
        self.mesh = self.d / "mesh"
        keys = f.issue(
            self.mesh,
            ["founder", "peer", "supplierB", "supplierC", "sponsor", "replacement"],
            self.pin,
        )
        put(self.out / "peers.json", keys)
        self.founding = ExitStack()
        self.stack.callback(self.founding.close)
        self.servers = {
            a: s.enter_context(service(self.mesh / a))
            for a, s in [("founder", self.founding), ("peer", self.stack)]
        }
        # Preprovision the replacement gateway before service begins. It has
        # a distinct, deliberately empty database and no economic permission.
        self.kill("E")
        self.home("E").rename(self.d / "initial-E")
        old = self.roster.pop("E")
        self.start_actor("E")
        self.alternate = self.roster.pop("E")
        self.kill("E")
        assert self.alternate != old
        self.home("E").rename(self.d / "alternate-E")
        (self.d / "initial-E").rename(self.home("E"))
        self.roster["E"] = old
        self.start_actor("E")
        self.port = self.join("E")
        for actor in "ABCD":
            self.restart(actor)
        self.log("standby", gateway=self.alternate)

    def broadcast(self, actor, kind, cid, payload):
        fact = f.publish(self.mesh / actor, kind, cid, 1, payload, ttl=540)
        for name, port in self.servers.items():
            got = f.call(self.mesh / actor, port, name, "facts.append", dict(fact=fact))
            assert got["accepted"] == f.digest(fact)
        return fact

    def shop(self, n):
        plan = super().shop(n)
        if n == 1:
            for actor in "BC":
                self.broadcast(
                    "supplier" + actor,
                    "offer",
                    self.pin,
                    dict(
                        service="layout",
                        provider=actor,
                        operations=["service.quote"],
                        settlement="AssetLink",
                        assurance="software",
                    ),
                )
        return plan

    def reserve(self, bundle):
        r = super().reserve(bundle)
        data = json.dumps([bundle, r], sort_keys=True, separators=(",", ":"))
        self.broadcast("sponsor", "obligation", r["id"], data)
        return r

    def disappear(self):
        super().disappear()
        self.founding.close()
        del self.servers["founder"]
        self.live = 5
        for i in (5, 6):
            self.kill("v" + str(i))
        self.removed = [
            self.mesh / "founder",
            self.home("E"),
            self.home("A"),
            self.d / "nodes/5",
            self.d / "nodes/6",
        ]
        for p in self.removed:
            p.rename(p.with_suffix(".offline"))
            p.with_suffix(".offline").chmod(0)
        self.lost_epoch = self.epoch()
        v = max(self.versions())
        self.until(lambda: min(self.versions()) > v + 2)
        self.log(
            "founder offline",
            seats=[5, 6],
            prior=v,
            versions=self.versions(),
            epoch=self.lost_epoch,
        )

    def versions(self):
        return [int(self.read(i)["ledger_version"]) for i in range(self.live)]

    def split(self, seats):
        if seats == 4:
            self.kill("v4")
            self.live = 4
        else:
            self.nodes([4])
            self.live = 5
            self.until(lambda: self.up(4))
        self.log("network", connected=self.live, versions=self.versions())

    def up(self, i):
        try:
            return self.read(i)["chain_id"] == 4
        except OSError:
            return False

    def recover(self):
        d = self.mesh / "replacement"
        trust, _ = f.config(d)
        page = f.call(d, self.servers["peer"], "peer", "events.read", dict(after=0))
        facts = [f.fact(x, trust) for x in page["facts"]]
        assert {v["actor"] for v in facts if v["kind"] == "offer"} == {
            "supplierB",
            "supplierC",
        }
        (outstanding,) = [
            v for v in facts if v["kind"] == "obligation" and v["actor"] == "sponsor"
        ]
        bundle, r = json.loads(outstanding["payload"])
        assert r["id"] == outstanding["conversation"] and trust["domain"] == self.pin
        (self.d / "alternate-E").rename(self.home("E"))
        self.roster["E"] = self.alternate
        super().recover()
        assert self.exchange("E", "register", bundle, r)
        self.log(
            "independent recovery",
            id=r["id"],
            gateway=self.alternate,
            cursor=page["cursor"],
            sources=len(facts),
        )
        put(self.out / "portable.json", page)

    def market(self):
        super().market()
        self.until(lambda: self.epoch() >= self.lost_epoch + 2, 160)
        r = self.receipts[0]
        assert self.recheck(r)["version"] == r["version"]
        v = max(self.versions())
        self.log(
            "founder absent through epochs",
            epoch=self.epoch(),
            versions=self.versions(),
        )
        for p in self.removed:
            p.with_suffix(".offline").chmod(0o700)
        for p in self.removed[-2:]:
            p.with_suffix(".offline").rename(p)
        # Retire the original directory credential at the surviving endpoint.
        # Reload the peer trust file before any founder process can reconnect.
        self.stack.close()
        trust, _ = f.config(self.mesh / "peer")
        del trust["peers"]["founder"]
        (self.mesh / "peer/config.json").write_bytes(f.encode(trust))
        with service(self.mesh / "peer") as peer:
            denied(
                lambda: f.call(
                    self.mesh / "founder.offline", peer, "peer", "link.negotiate", {}
                )
            )
            rows = f.call(
                self.mesh / "replacement", peer, "peer", "events.read", dict(after=3)
            )
            assert len(rows["facts"]) == 5
        self.live = 7
        self.nodes([5, 6])
        self.until(lambda: self.ready() and min(self.versions()) > v + 3, 180)
        self.log("return", versions=self.versions(), stale_directory="rejected")
        assert self.recheck(r)["version"] == r["version"]


def main():
    c = IndependentMarket("e2p1c1")
    try:
        with ExitStack() as c.stack:
            c.setup()
            c.market()
    finally:
        for p in getattr(c, "removed", []):
            q = p.with_suffix(".offline")
            if q.exists():
                q.chmod(0o700)
        c.close()
        trace = c.consensus_trace()
    assert trace["conflicts"] == 0
    data = wallet(c, "audit", c.pin, c.waypoint, at=c.d)
    put(c.out / "audit.json", data)
    review(c.out.resolve(), boundary_seats=4)
    (c.out.parent / "flagship").write_text(c.name + "\n")
    print(c.name, data["status"])


if __name__ == "__main__":
    main()
