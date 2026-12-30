"""A credential issuer, a separate bounded opening-capital steward and a one-shot publisher."""

import hashlib
import secrets
import time
from pathlib import Path
from channel import (
    Channel,
    Ed25519PublicKey,
    digest,
    encode,
    load,
    port,
    require,
    save,
    word,
)
from native19 import Wallet, note, short


class Registry:
    def __init__(self, c, w):
        self.c, self.w = c, w
        self.pending = {}
        self.rows = load("roster.json") if Path("roster.json").exists() else {}
        self.link = Channel(c["pin"], self.dispatch)
        self.link.start()
        save(
            "endpoint.json",
            dict(url=self.link.url, issuer=self.link.key, cert=self.link.cert),
        )

    def dispatch(self, pk, method, args):
        if method == "discover":
            require(not args)
            require(pk in self.pending or len(self.pending) < 128, "BUSY")
            challenge = secrets.token_hex(32)
            self.pending[pk] = (challenge, time.time() + 120)
            return [self.c["publisher"], *self.c["apis"], self.c["charter"], challenge]
        if method == "enroll":
            invitation, challenge, native, url, cert, role, sig = args
            word(cert)
            port(url)
            token = digest(word(invitation))
            require(self.c["eligibility"].get(token) == role)
            require(
                self.pending.get(pk, ("", 0))[0] == challenge
                and self.pending[pk][1] >= time.time()
            )
            del self.pending[pk]
            body = [
                "register",
                self.c["pin"],
                self.c["charter"],
                invitation,
                challenge,
                pk,
                native,
                url,
                cert,
                role,
            ]
            Ed25519PublicKey.from_public_bytes(word(native)).verify(
                word(sig, 64), encode(body)
            )
            who = hashlib.sha3_256(word(native) + b"\0").hexdigest()
            row = [who, pk, url, cert, role]
            if token in self.rows:
                entry = self.rows[token]
                require(entry["row"] == row, "CONFLICT")
                return [entry["hash"]]
            require(
                all(
                    e["row"][0] != who and e["row"][1] != pk for e in self.rows.values()
                )
            )
            now = int(self.w.read()["ledger_timestamp"]) // 1000000
            permit = [who, pk, int(role), now + 3500]
            save("authority.json", permit)
            h, _ = self.w.action("permit", *permit)
            self.rows[token] = dict(row=row, hash=h)
            save("roster.json", self.rows)
            note("permit", address=who, role=role)
            return [h]
        if method == "members":
            require(not args and any(v["row"][1] == pk for v in self.rows.values()))
            active = {
                (short(m["who"]), short(m["key"]))
                for m in self.w.state()["members"]
                if m["active"]
            }
            return [
                x
                for rec in self.rows.values()
                if tuple(rec["row"][:2]) in active
                for x in rec["row"]
            ]
        raise ValueError("UNSUPPORTED")


def main():
    c = load("local.json")
    w = Wallet(c, c["publisher"], c["apis"])
    if c["type"] == "publisher":
        w.action("form", c["charter"], c["registrar"], c["steward"])
        return
    if c["type"] == "registry":
        reg = Registry(c, w)
        while True:
            time.sleep(1)
    else:
        # Eligibility is embedded in native roles. The steward has a hard on-chain allocation limit.
        while True:
            m = w.state()
            capital = [
                short(x["who"])
                for x in m["members"]
                if x["active"] and int(x["role"]) == 1 and int(x["granted"]) == 0
            ]
            save("capital.json", capital)
            for addr in capital:
                w.action("grant", addr, c["opening"])
            for j in m["jobs"]:
                if int(j["state"]) == 5 and int(j["code"]) == (
                    1 if int(j["a"]) + int(j["b"]) <= 98 else 2
                ):
                    w.action("resolve", short(j["id"]))
            time.sleep(1)


if __name__ == "__main__":
    main()
