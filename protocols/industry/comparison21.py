"""Fixed-decision controls. Ephemeral keys, no API, storage or network."""

import json
from collections import Counter
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from policy import CLIENTS, LIMIT, check, witness


class Book:
    """One participant in a replay. Inputs contain no native private keys."""

    def __init__(self, clients, public):
        self.keys = public
        self.credit = Counter({k: LIMIT for k in clients})
        self.gross = Counter()
        self.owed = {}
        self.seen = {}
        self.fees = 0

    def consume(self, message, signatures):
        pin, version, op, j = json.loads(message)
        parties = j["root"], j["supplier"]
        check(len(signatures) == 2 and parties[0] != parties[1])
        for key, sig in zip(parties, signatures):
            self.keys[key].verify(sig, message)
        if version in self.seen:
            check(self.seen[version] == message)
            return False
        check(version > max(self.seen, default=-1))
        check(op in ("book", "pay", "return"))
        key = (pin, j["id"])
        buyer, seller = parties
        amount = j["price"]
        if op == "book":
            check(j["state"] == 1 and key not in self.owed)
            check(self.credit[buyer] >= amount and self.gross[buyer] + amount <= LIMIT)
            check(sum(self.gross.values()) + amount <= 3000000)
            self.owed[key] = j
            self.credit[buyer] -= amount
            self.gross[buyer] += amount
        else:
            initial = self.owed[key]
            check(
                all(
                    initial[k] == j[k]
                    for k in initial
                    if k not in {"result", "right", "state", "review"}
                )
            )
            valid = bool(j["review"]) and (j["result"], j["right"]) == witness(
                j["stage"], j["a"], j["b"]
            )
            check((op, j["state"]) == (("pay", 4) if valid else ("return", 5)))
            del self.owed[key]
            if valid:
                self.credit[seller] += amount - 40000
                self.fees += 40000
            else:
                self.credit[buyer] += amount
        self.seen[version] = message
        check(
            sum(self.credit.values())
            + self.fees
            + sum(q["price"] for q in self.owed.values())
            == 2 * LIMIT
        )
        return True


def bound(choices):
    """Perfect foreknowledge, successful low bids, no gas or supplier limits."""
    total = 0
    for client in CLIENTS:
        dp = {0: 0}
        for r in choices:
            if r["customer"] != client:
                continue
            v = r["need"]["value"]
            price = min(r["quotes"].values())
            outside = max(0, v - r["need"]["local"])
            nxt = {k: s + outside for k, s in dp.items()}
            for k, s in dp.items():
                if k + price <= LIMIT:
                    nxt[k + price] = max(nxt.get(k + price, 0), s + v - price)
            dp = nxt
        total += max(dp.values())
    return total


def fixed(report, addresses, states, versions):
    # Never use the real controllers. This measures the accounting attainable
    # if counterparties sign even when an original actor went missing.
    keys = {p["id"]: Ed25519PrivateKey.generate() for p in report["people"]}
    public = {k: key.public_key() for k, key in keys.items()}
    direct, *copies = [Book([addresses[n] for n in CLIENTS], public) for _ in range(4)]
    log = []
    for (fn, ident), v in sorted(versions.items(), key=lambda item: item[1]):
        if fn not in ("order", "consume", "refund", "resolve"):
            continue
        j = next(j for j in states[v]["jobs"] if j["id"] == ident)
        op = {1: "book", 4: "pay", 5: "return"}[j["state"]]
        msg = json.dumps(
            [report["pin"], v, op, j], sort_keys=True, separators=(",", ":")
        ).encode()
        pair = [keys[j[k]].sign(msg) for k in ("root", "supplier")]
        log.append((msg, pair))
        check(direct.consume(msg, pair))
        # Withhold from one replica until the two others commit. Catch it
        # up in sequence before the next round, then exercise duplicate retry.
        for i in (0, 1, 2):
            replica = copies[(v + i) % 3]
            check(replica.consume(msg, pair) and not replica.consume(msg, pair))
    for book in [direct, *copies]:
        check(not book.owed and book.fees == report["operatorFees"])
        check(
            all(
                (book.credit[p["id"]], book.gross[p["id"]]) == (p["credit"], p["gross"])
                for p in report["people"]
            )
        )
    # Execute the same manufacturing algorithms on every submitted need,
    # including those declined by the market.
    cells = 0
    for row in report["choices"]:
        a, b = row["need"]["a"], row["need"]["b"]
        left, right = witness(1, a, b)
        u, v = witness(2, left - 2, right - 4)
        joint, end = witness(3, u, v)
        check((joint, end - joint) == (a, b) and end <= 92)
        cells += end
    return dict(
        directAgreements=len(log),
        replicatedCommits=len(log),
        retryRejections=3 * len(log),
        allNeedsDirectCells=cells,
        perfectFillBuyerUpperBound=bound(report["choices"]),
        limits="Fixed native decisions, synthetic bilateral assent, in-memory replica catch-up, no network fault or operating cost equivalence. Direct cells assume every requested bar is available.",
    )
