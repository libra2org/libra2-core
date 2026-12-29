"""Signed operator manifest exchange. Only public files cross operator boundaries."""

import argparse
import os
import secrets
import tempfile
import time
from pathlib import Path

from conformance import denied
from federation import (
    Ed25519PrivateKey,
    decode,
    digest,
    encode,
    public,
    require,
    sign,
    verify,
)


def write(path, data):
    with path.open("xb") as out:
        os.fchmod(out.fileno(), 0o600)
        out.write(data)


def key(folder, role="admission"):
    return Ed25519PrivateKey.from_private_bytes((folder / role).read_bytes())


def provision(folder, domain, operator, seats):
    require(len(domain) == 64 and bytes.fromhex(domain).hex() == domain)
    require(
        1 <= len(seats) <= 2
        and len(set(seats)) == len(seats)
        and all(0 <= s < 7 for s in seats)
    )
    folder.mkdir(mode=0o700)
    roles = ["admission", "recovery", "identity", "measurement"] + [
        "seat" + str(i) for i in seats
    ]
    for role in roles:
        write(folder / role, Ed25519PrivateKey.generate().private_bytes_raw())
    record = dict(
        protocol="XI/1",
        domain=domain,
        operator=operator,
        seats=seats,
        keys={r: public(key(folder, r)) for r in roles},
    )
    signed = sign(key(folder), record)
    write(folder / "public.json", encode(signed))
    return record["keys"]["admission"]


def assemble(trust, domain, submissions):
    operators = {}
    keys = set()
    assigned = set()
    for signed in submissions:
        name = signed["body"]["operator"]
        r = verify(signed, trust[name])
        seats = r["seats"]
        require(
            name not in operators and r["domain"] == domain and r["protocol"] == "XI/1"
        )
        require(
            1 <= len(seats) <= 2
            and all(type(i) == int and i not in assigned for i in seats)
        )
        require(r["keys"]["admission"] == trust[name])
        require(
            set(r["keys"])
            == {
                "admission",
                "identity",
                "measurement",
                "recovery",
                *("seat" + str(i) for i in seats),
            }
        )
        for k in r["keys"].values():
            require(bytes.fromhex(k).hex() == k and len(k) == 64 and k not in keys)
            keys.add(k)
        assigned.update(seats)
        operators[name] = r
    require(
        assigned == set(range(7))
        and sum(len(x["seats"]) for x in operators.values()) == 7
        and set(operators) == set(trust)
    )
    return dict(protocol="XI/1", domain=domain, quorum=5, operators=operators)


def agreement(group, folder):
    pub = decode((folder / "public.json").read_bytes())["body"]
    require(pub == group["operators"][pub["operator"]])
    for role, pk in pub["keys"].items():
        require(public(key(folder, role)) == pk)
    return sign(
        key(folder), dict(operator=pub["operator"], configuration=digest(group))
    )


def check(group, packets):
    remaining = set(group["operators"])
    for packet in packets:
        name = packet["body"]["operator"]
        require(name in remaining)
        b = verify(packet, group["operators"][name]["keys"]["admission"])
        require(b == dict(operator=name, configuration=digest(group)))
        remaining.remove(name)
    require(not remaining)
    return digest(group)


class Identity:
    """Persist and replay a hash-linked record under the original pinned operator."""

    def __init__(self, manifest, policy, history=()):
        self.manifest = manifest
        self.state = dict(
            principal=digest(manifest),
            domain=manifest["domain"],
            generation=1,
            key=manifest["keys"]["identity"],
            policy=policy,
            status="active",
        )
        self.history = []
        for update in history:
            self.advance(update)

    def advance(self, update):
        s = self.state
        require(s["status"] != "retired")
        b = verify(update, self.manifest["keys"]["recovery"])
        require(
            b["previous"] == digest(s)
            and b["status"] in ["active", "revoked", "retired"]
        )
        require(len(b["key"]) == 64 and bytes.fromhex(b["key"]).hex() == b["key"])
        if b["status"] == "active":
            require(
                b["key"] != self.manifest["keys"]["identity"]
                and all(u["body"]["key"] != b["key"] for u in self.history)
            )
        self.state = dict(
            s, generation=s["generation"] + 1, key=b["key"], status=b["status"]
        )
        self.history.append(update)

    def challenge(self):
        self.nonce = secrets.token_hex(32)
        return dict(nonce=self.nonce, identity=digest(self.state))

    def attest(self, packet, measurement, minimum=0):
        b = verify(packet, self.manifest["keys"]["measurement"])
        require(
            self.state["status"] == "active" and minimum == 0 and b["assurance"] == 0
        )
        require(
            b["nonce"] == self.nonce
            and b["identity"] == digest(self.state)
            and b["measurement"] == measurement
        )
        require(time.time() < b["expires"] <= time.time() + 60)
        self.nonce = None
        return "A0"


def drill():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        domain = secrets.token_hex(32)
        trust = {
            str(i): provision(root / str(i), domain, str(i), seats)
            for i, seats in enumerate([[0, 1], [2, 3], [4], [5, 6]])
        }
        records = [decode((root / i / "public.json").read_bytes()) for i in trust]
        g = assemble(trust, domain, records)
        votes = [agreement(g, root / i) for i in trust]
        check(g, votes)
        denied(lambda: check(g, votes[:-1]))
        denied(lambda: assemble(trust, "other", records))
        denied(lambda: assemble(trust, domain, records + [records[0]]))
        d = root / "1"
        record = g["operators"]["1"]
        identity = Identity(record, digest(["quote"]))

        def proof():
            return sign(
                key(d, "measurement"),
                dict(
                    identity.challenge(),
                    measurement="test",
                    expires=int(time.time()) + 35,
                    assurance=0,
                ),
            )

        p = proof()
        denied(lambda: identity.attest(p, "test", 3))
        denied(lambda: identity.attest(p, "untrusted"))
        identity.attest(p, "test")
        denied(lambda: identity.attest(p, "test"))
        for state in ("active", "revoked", "active", "retired"):
            update = sign(
                key(d, "recovery"),
                dict(
                    previous=digest(identity.state),
                    key=public(Ed25519PrivateKey.generate()),
                    status=state,
                ),
            )
            identity.advance(update)
            denied(lambda: identity.advance(update))
            if state != "active":
                denied(lambda: identity.attest(proof(), "test"))
        require(
            Identity(record, digest(["quote"]), identity.history).state
            == identity.state
        )
    return dict(
        domains=[2, 2, 1, 2],
        agreement=4,
        assurance="A0",
        identity=identity.state["status"],
        hardware="unqualified",
        hosts=1,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "command",
        choices=["test", "init", "assemble", "agree", "check"],
        default="test",
        nargs="?",
    )
    p.add_argument("--folder", type=Path)
    p.add_argument("--domain")
    p.add_argument("--operator")
    p.add_argument("--seats", type=int, nargs="+")
    p.add_argument("--input", type=Path)
    p.add_argument("--records", nargs="+", type=Path)
    args = p.parse_args()
    if args.command == "test":
        out = drill()
    elif args.command == "init":
        out = provision(args.folder, args.domain, args.operator, args.seats)
    else:
        src = decode(args.input.read_bytes().rstrip())
        records = [decode(x.read_bytes().rstrip()) for x in args.records or []]
        if args.command == "assemble":
            out = assemble(src, args.domain, records)
        elif args.command == "agree":
            out = agreement(src, args.folder)
        else:
            out = check(src, records)
    print(encode(out).decode())
