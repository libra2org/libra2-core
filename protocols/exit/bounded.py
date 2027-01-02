"""The original principal under a finite, native precommitment: one worker, one bounded grant."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "continuity"))
from worker import Participant, check


class Bounded(Participant):
    def grants(self, late=False):
        check(not late and self.name == "east")
        name = "forge"
        key = self.name + "-" + name
        args = (self.id, self.a[key], self.a[name], self.c["bound"], self.c["until"])
        self.send(self.name, "grant", *args)
        self.send(key, "grant", *args)


if __name__ == "__main__":
    check(sys.argv[1] == "grants")
    Bounded().grants()
