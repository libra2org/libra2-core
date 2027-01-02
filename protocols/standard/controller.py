"""Engineering-only chain-4 principal. Binds a one-use revocation at admission."""

import sys, os
from effects import *
from worker import HOME, Participant, native19, load


class Owner(Participant):
    def wallet(self, key):
        if key != self.name:
            return super().wallet(key)
        os.chdir(HOME)
        if key not in self.wallets:
            native19.OPS["controller23"] = [
                "join",
                "grant",
                "deliver",
                "consume",
                "hold",
                "suspend",
            ]
            w = native19.Wallet(
                dict(self.c, type="controller23"), self.a["publisher"], self.urls
            )
            check(w.addr == self.id)
            self.wallets[key] = w
        return self.wallets[key]

    def revoke(self):
        intent = load("intent.json")
        t = intent["t"]
        _, m = proof(HOME, self.c, intent["before"], False)
        check(t["root"] == self.id and commit(agree(m, t)) == intent["commitment"])
        check(t["worker"] in [self.a[k] for k in self.c["children"]])
        self.send(self.name, "suspend", t["worker"])


if __name__ == "__main__":
    check(sys.argv[1] in ("admit", "grants", "revoke"))
    getattr(Owner(), sys.argv[1])()
