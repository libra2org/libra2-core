"""Fixed qualification requests. Labels are the only input to each isolated signer."""

from hashlib import sha256

ROOTS = ("buyer", "north", "south")
ACTORS = (
    "publisher",
    "registry",
    "steward",
    *ROOTS,
    "next",
    "one",
    "two",
    "three",
    "four",
    "five",
    "relay",
    "north_next",
    "south_next",
)


def plan(config):
    a = config["addresses"]
    deadline = config["until"]

    def token(label):
        return sha256(bytes.fromhex(config["pin"]) + label.encode("ascii")).hexdigest()

    cases = {}

    def add(label, who, fn, *args, abort=0):
        if label in cases or who not in ACTORS:
            raise ValueError(label)
        cases[label] = dict(who=who, fn=fn, args=list(args), abort=abort)

    add("charter", "publisher", "form", a["registry"], a["steward"])
    for who in ROOTS:
        add("nominate-" + who, "registry", "permit", a[who])
        add("admit-" + who, "steward", "permit", a[who])
        add(
            "enter-" + who,
            who,
            "join",
            a["next" if who == "buyer" else who + "_next"],
            5000000 if who == "buyer" else 0,
        )

    root = a["buyer"]
    north, south = a["north"], a["south"]
    for worker, vendor in (("one", north), ("two", south), ("three", north)):
        add(
            "mandate-" + worker,
            "buyer",
            "grant",
            root,
            a[worker],
            vendor,
            600000,
            deadline,
        )
    add("alias", "buyer", "grant", root, a["steward"], north, 500000, deadline, abort=1)
    add("redirect", "one", "order", token("redirect"), south, 120000, 38, 51, abort=1)
    add("regrant", "one", "grant", root, a["four"], north, 500000, deadline, abort=1)
    add("empty", "south", "grant", south, a["five"], north, 300000, deadline)
    add(
        "no-funding", "five", "order", token("unfunded"), north, 200000, 40, 40, abort=6
    )
    wrong, good, late, earned = map(token, ("wrong", "good", "late", "earned"))
    add("first", "one", "order", wrong, north, 300000, 38, 52)
    add("second", "two", "order", good, south, 300000, 58, 50)
    add("excess-open", "three", "order", token("extra"), north, 120000, 33, 55, abort=3)
    add("seize", "buyer", "withdraw", root, 4400001, abort=6)
    add("wrong", "north", "deliver", wrong, 2)
    add("pay-false", "buyer", "consume", wrong, abort=4)
    add("dispute", "buyer", "hold", wrong)
    add("good", "south", "deliver", good, 2)
    add("pay", "buyer", "consume", good)
    add("revoke", "buyer", "suspend", a["one"])
    add("revoked", "one", "order", token("revoked"), north, 120000, 33, 55, abort=1)
    add("freeze", "next", "rotate", root)
    add("confiscate", "buyer", "withdraw", root, 100, abort=1)
    add("frozen", "three", "order", token("freeze"), north, 120000, 33, 55, abort=1)
    add("ratify", "steward", "rotate", root)
    add("old-key", "buyer", "withdraw", root, 100, abort=1)
    add("stale", "three", "order", token("old"), north, 120000, 33, 55, abort=1)
    add("new-key", "next", "grant", root, a["four"], north, 1000000, deadline)
    add("third", "four", "order", late, north, 400000, 29, 70)
    add("early", "relay", "refund", late, abort=5)
    add("exit-free", "next", "withdraw", root, 4000000)
    add("refund-bad", "relay", "resolve", wrong)
    add("double", "relay", "resolve", wrong, abort=4)
    add("lifetime", "four", "order", token("wealth"), north, 120000, 33, 55, abort=3)
    add("retire", "next", "leave", root)
    add("reinvest", "five", "order", earned, north, 200000, 34, 64)
    add("deliver-earned", "north", "deliver", earned, 1)
    add("exit-provider", "north", "leave", north)
    add("exit-customer", "south", "leave", south)
    add("retired", "five", "order", token("retired"), north, 120000, 33, 55, abort=1)
    add("no-parties", "relay", "resolve", earned)
    add("timeout", "relay", "refund", late)
    add("double-refund", "relay", "refund", late, abort=5)
    add("reclaim", "next", "withdraw", root, 700000)
    add("overdraw", "next", "withdraw", root, 1, abort=6)
    return cases
