"""Operational role with local signed announcement replicas and a narrow mandate gate.
This extra preflight is outside the frozen benchmark. Consensus always rechecks transitions.
"""

from market import Agent, SERVICE, digest, valid, put, read, inspect, shelf
import sys, time, subprocess
import urllib.request, urllib.error, http.client, hashlib


class Loopback(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise PermissionError("no redirects")


def eligible(ad, sig, net, index, m, now):
    if not isinstance(ad, list) or len(ad) != 7 or any(type(x) != int for x in ad[2:]):
        return False
    return (
        ad[:6] == [net, SERVICE, 1, index, m["generation"], 1]
        and m["status"] == "active"
        and now < ad[6] <= now + 180_000_000
        and valid(m["work"], "ad", ad, sig)
    )


def mandate(net, book, i, now, goal, offer, until):
    """Reject even an authentic quote when a narrower factory limit would be exceeded."""
    bid, sig, task, base = offer
    dep, service, rid, buyer, seller, g, k, start, target, price, expiry, rnd = bid
    if not all(
        type(x) == int for x in (i, buyer, seller, g, start, target, price, expiry, rnd)
    ):
        return False
    if not (
        0 <= seller < len(book["members"])
        and dep == net == book["deployment"]
        and service == SERVICE
        and buyer == i
    ):
        return False
    m = book["members"][i]
    provider = book["members"][seller]
    rev = book["rev"] + 1
    line = [x for x in book["members"] if x["root"] == m["root"]]
    return (
        m["root"] != provider["root"]
        and not book["active"]
        and all(x["status"] == "active" and x["until"] >= rev for x in [m, provider])
        and rev <= 512
        and m["calls"] < 500
        and sum(x["calls"] for x in line) < 700
        and provider["generation"] == g
        and provider["sales"] < 150
        and rnd in range(3)
        and rid == digest("request", [net, i, goal["job"], k, book["rev"]])
        and rid not in book["consumed"]
        and len(book["consumed"]) < 32
        and k not in book["paid"]
        and task == goal["task"]
        and k == digest("task", task)
        and base == shelf(task)
        and start == inspect(task, base)
        and 0 < target < start
        and 0
        < price
        <= min(
            goal["budget"],
            book["cash"][i],
            8 * (start - target),
            12,
            1350 - m["spent"],
            1800 - sum(x["spent"] for x in line),
        )
        and now
        < until
        == expiry
        <= now + min(goal["ttl_us"], goal["deadline_ms"] * 1000, 30_000_000)
        and valid(provider["work"], "quote", bid, sig)
    )


class Guarded(Agent):
    def ads(self):
        result = {}
        for i, m in enumerate(self.book["members"][:3]):
            if (
                i == self.id
                or self.book["members"][self.id]["root"] == m["root"]
                or m["until"] <= self.book["rev"]
            ):
                continue
            replica = self.d / f"ad-{i}.report"
            for f in [self.mail / f"ad-{i}", replica]:
                try:
                    if f.is_symlink() or not f.is_file() or f.stat().st_size > 1024:
                        continue
                    ad, sig = read(f)
                    if not eligible(ad, sig, self.net, i, m, self.now):
                        continue
                    result[i] = ad
                    if f != replica:
                        put(replica, [ad, sig])
                    break
                except (OSError, ValueError, TypeError):
                    continue
        return result

    def purchase(self, goal):
        self.goal = goal
        pending = self.d / f"pending-{goal['job']}"
        if pending.exists():
            row, request, bid, rev = read(pending)
            if self.watch()["rev"] == rev - 1:
                sig = next(s for q, s in row["offers"] if q == bid)
                self.broadcast({"Open": [bid, sig, goal["task"], row["base"]]}, bid[10])
        return super().purchase(goal)

    def reconcile_outbox(self, rev, action):
        data = (self.d / f"signed-{rev}.bcs").read_bytes()
        proposal = read(self.d / "proposal.json")
        if action != proposal["action"] or proposal["payer"] != self.id:
            raise PermissionError("changed retry")
        h = hashlib.sha3_256
        tx = "0x" + h(h(b"LIBRA::Transaction").digest() + bytes(1) + data).hexdigest()
        marker = self.mail / f"tx-{rev}.json"
        if marker.exists() and read(marker) != [self.id, tx]:
            raise PermissionError("conflicting transaction")
        put(marker, [self.id, tx])
        host = read(self.d / "deployment.json")["api"]
        if not (host.startswith("127.0.0.1:") and host[10:].isdigit()):
            raise PermissionError("address")
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}), Loopback)
        for attempt in range(4):
            req = urllib.request.Request(
                "http://" + host + "/v1/transactions",
                data,
                {"Content-Type": "application/x.libra2.signed_transaction+bcs"},
            )
            try:
                with client.open(req, timeout=3):
                    break
            except urllib.error.HTTPError as e:
                if e.code == 400:
                    break
                raise
            except (OSError, http.client.HTTPException):
                time.sleep(0.2 * (1 + attempt))
        self.watch(rev)
        put(
            self.d / f"broadcast-{rev}.json",
            dict(client="rust", rev=rev, hash=tx, recovery="identical bytes"),
        )
        return rev

    def broadcast(self, action, end=None, proofs=None, actor=None):
        if "Open" in action:
            if not mandate(
                self.net, self.book, self.id, self.now, self.goal, action["Open"], end
            ):
                raise PermissionError("outside factory limits")
        elif "Deliver" in action:
            op, t, p = action["Deliver"]
            q = self.book["active"]
            if not q or not (
                self.id == q[4]
                and digest("quote", q) == op
                and digest("task", t) == q[6]
                and 0 < inspect(t, p) <= q[8]
                and end == q[10]
            ):
                raise PermissionError("outside delivery")
        elif list(action) not in [["Activate"], ["Expire"]]:
            raise PermissionError("scope")
        rev = self.book["rev"] + 1
        outbox = self.d / f"signed-{rev}.bcs"
        if outbox.exists():
            return self.reconcile_outbox(rev, action)
        try:
            return super().broadcast(action, end, proofs, actor)
        except (RuntimeError, subprocess.TimeoutExpired):
            if not outbox.exists():
                raise
            return self.reconcile_outbox(rev, action)


if __name__ == "__main__":
    Guarded(sys.argv[1]).main()
