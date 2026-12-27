"""No relay. A sponsor constructs the outer message from the buyer's approved quote."""

from market import *


class Participant(Agent):
    def broadcast(self, action, end=None, proofs=None, actor=None):
        if "Open" in action and self.book["members"][self.id]["buys"] == 1:
            proposal = dict(actor=self.id, payer=2, action=action, until=end)
            rev = self.book["rev"] + 1
            command = [
                self.net,
                rev,
                self.id,
                self.book["members"][self.id]["generation"],
                2,
                end,
                action,
            ]
            proposal["endorsements"] = [sign(self.buy, "intent", command)]
            put(self.mail / "authorized", proposal)
            wait(lambda: (self.mail / "sponsored").exists(), 40)
            assert read(self.mail / "sponsored") == rev
            return rev
        return super().broadcast(action, end, proofs, actor)

    def service(self):
        if self.id != 2:
            return super().service()
        if (
            not (self.mail / "authorized").exists()
            or (self.mail / "sponsored").exists()
        ):
            return
        p = read(self.mail / "authorized")
        b = self.watch()
        rev = b["rev"] + 1
        assert (
            p["actor"] == 0
            and p["payer"] == 2
            and list(p["action"]) == ["Open"]
            and b["active"] is None
        )
        q = p["action"]["Open"][0]
        assert q[3] == 0 and q[4] == 1 and q[9] <= 8
        message = [
            self.net,
            rev,
            0,
            b["members"][0]["generation"],
            2,
            p["until"],
            p["action"],
        ]
        assert valid(b["members"][0]["buy"], "intent", message, p["endorsements"][0])
        put(self.d / "proposal.json", p)
        client = self.conf["client"]
        cmd = {
            "python": [sys.executable, "-B", os.environ["PYCLIENT"], self.d],
            "typescript": [os.environ["NODE"], os.environ["TSCLIENT"], self.d],
            "rust": [self.bin, "submit", self.d],
        }[client]
        sp.run(cmd, check=True, timeout=30)
        b = self.watch(rev)
        assert b["active"] == q and b["cash"][2] == 0
        put(
            self.d / f"broadcast-{rev}.json",
            dict(
                rev=rev,
                client=client,
                role="sponsor",
                hash=read(self.mail / f"tx-{rev}.json")[1],
            ),
        )
        put(self.mail / "sponsored", rev)


if __name__ == "__main__":
    Participant(sys.argv[1]).main()
