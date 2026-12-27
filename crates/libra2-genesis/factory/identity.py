"""Isolated protocol conformance fixture. Its prearranged actions are excluded from utility scoring."""

from wire import *
from sheet import FIXTURE, OFFER, shelf


def scale(x):
    return [10 * x, 10 * x, [[i, w * x, h * x, 0, 0] for i, w, h, _, _ in FIXTURE[2]]]


def plan(x):
    return [[i, s, l * x, t * x, 0] for i, s, l, t, r in OFFER]


def pk(k):
    return k.verify_key.encode().hex()


def next_keys(path):
    if not path.exists():
        with path.open("xb") as f:
            f.write(os.urandom(64))
            f.flush()
            os.fsync(f.fileno())
    data = path.read_bytes()
    return SigningKey(data[:32]), SigningKey(data[32:])


# For each round the designated independent wallets authorize only this exact test action.
# IDs 0..2 are the original principals, 3 is the issuer and 4 is the child.
class Fixture(Wallet):
    def run(self):
        i = self.id
        if i < 3:
            self.start()
        else:
            if i == 4:
                put(self.mail / "childpub", [pk(self.buy), pk(self.work)])
            put(self.d / "ready", True)
        wait(lambda: (self.mail / "run").exists())
        cases = {
            2: ("reserve", 0, 1, 1),
            3: ("rotate", 0),
            4: ("rotate", 1),
            5: ("deliver", 1, 1),
            6: ("reserve", 0, 1, 2),
            7: ("deliver", 1, 2),
            8: ("reserve", 0, 1, 3),
            9: ("deliver", 1, 3),
            10: ("reserve", 1, 2, 4),
            11: ("deliver", 2, 4),
            12: ("child", 1),
            13: ("delegate", 1),
            14: ("vote", 0),
            15: ("suspended", 3),
            16: ("active", 3),
            17: ("revoked", 3),
            18: ("retired", 1),
            19: ("active", 0),
            20: ("active", 0),
        }
        if i == 1 and (self.d / "restart").exists():
            wait(lambda: (self.mail / "restart-ok").exists())
        for rev, case in cases.items():
            op, actor, *params = case
            if (self.mail / f"confirmed-{rev}").exists():
                continue
            if rev > 2:
                wait(lambda: (self.mail / f"confirmed-{rev-1}").exists(), 180)
            if i == 1 and rev == 6 and not (self.d / "restart").exists():
                put(self.d / "restart", True)
                os._exit(71)
            if rev >= 6:
                wait(lambda: (self.mail / "restart-ok").exists())
            authority = actor if actor != 3 else 4
            payer = actor if actor < 3 else 0
            if op == "reserve":
                roster = [actor]
                needed = {actor, params[0]}
            elif op == "rotate":
                roster = [actor, 3, actor, actor]
                needed = {actor, 3}
            elif op == "child":
                roster = [actor, 3, 4, 4]
                needed = {actor, 3, 4}
            elif op == "vote":
                roster = [0, 4, 2]
                needed = set(roster)
            elif op in ["active", "suspended", "revoked", "retired"]:
                roster = [3] + ([authority] if op == "active" else [])
                needed = set(roster + [payer])
            else:
                roster = [actor]
                needed = set(roster)
            if i not in needed:
                continue
            b = self.watch(rev - 1)
            assert b["rev"] == rev - 1

            def share(name, value=None):
                p = self.mail / (str(rev) + "-" + name)
                if value != None:
                    put(p, value)
                wait(p.exists)
                return read(p)

            end = share("until", self.now + 29_000_000 if i == payer else None)
            if op == "reserve":
                seller, n = params
                t = scale(n)
                bid = [
                    self.net,
                    "sheet.layout.v1",
                    digest("case", [self.net, n]),
                    actor,
                    seller,
                    b["members"][seller]["generation"],
                    digest("task", t),
                    2,
                    1,
                    8 if actor == 0 else 2,
                    end,
                    0,
                ]
                signature = share(
                    "quote", sign(self.work, "quote", bid) if i == seller else None
                )
                if i == seller:
                    continue
                action = {"Open": [bid, signature, t, shelf(t)]}
            elif op == "deliver":
                q = b["active"]
                n = params[0]
                end = q[10]
                assert (
                    q[4] == actor
                    and q[6] == digest("task", scale(n))
                    and inspect(scale(n), plan(n)) == 1
                )
                action = {"Deliver": [digest("quote", q), scale(n), plan(n)]}
            elif op == "rotate":
                keys = next_keys(self.d / "successor") if i == actor else []
                action = {
                    "Rotate": share(
                        "new", [pk(x) for x in keys] if i == actor else None
                    )
                }
            elif op == "child":
                action = {"Child": read(self.mail / "childpub")}
            elif op == "delegate":
                action = {"Delegate": 3}
            elif op == "vote":
                action = {"Vote": 1}
            else:
                action = {"Status": [actor, rev if rev == 19 else 512, op]}
            cmd = [
                self.net,
                rev,
                actor,
                b["members"][actor]["generation"],
                payer,
                end,
                action,
            ]
            for j, who in enumerate(roster):
                if i != who:
                    continue
                key = self.work if op == "deliver" else self.buy
                if op == "rotate" and j >= 2:
                    key = keys[j - 2]
                if op == "child" and i == 4:
                    key = [self.buy, self.work][j - 2]
                share("signature" + str(j), sign(key, "intent", cmd))
            if i != payer:
                continue
            signatures = [share("signature" + str(j)) for j in range(len(roster))]
            try:
                self.broadcast(action, end, signatures, actor)
            except (RuntimeError, sp.TimeoutExpired):
                # An indeterminate HTTP result never permits issuing a different packet.
                import urllib.request, urllib.error, http.client

                data = (self.d / f"signed-{rev}.bcs").read_bytes()
                host = read(self.d / "deployment.json")["api"]
                assert host.startswith("127.0.0.1:") and host[10:].isdigit()
                client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                for _ in range(3):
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
                        time.sleep(0.25)
                put(
                    self.d / f"resubmit-{rev}.report",
                    dict(uncertain=True, revision=rev),
                )
            after = self.watch(rev)
            if op == "rotate":
                assert after["members"][i]["generation"] == 1
                data = (
                    b"".join(bytes(x) + bytes(x.verify_key) for x in keys)
                    + (self.d / "keys").read_bytes()[128:]
                )
                temp = self.d / "update"
                temp.write_bytes(data)
                os.replace(temp, self.d / "keys")
                self.reload()
            put(self.mail / f"confirmed-{rev}", [rev, self.version])
        wait(lambda: (self.d / "stop").exists(), 240)


if __name__ == "__main__":
    Fixture(sys.argv[1]).run()
