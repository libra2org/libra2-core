"""Select a read-only projection from one integrated deployment."""

import sys
from accounting import *

d = run_dir()
topic = sys.argv[1].removeprefix("v130-")
a = load(d, "accounting")
trades = load(d, "trades")
events = load(d, "dialogs")["buyer0"]


def frame(method):
    for q, r in events:
        if q["body"]["method"] == method:
            return r["body"]["result"]["pair"][1]["body"]["result"]


choices = {
    "capabilities": lambda: frame("market.discover"),
    "discovery": lambda: frame("market.discover"),
    "negotiation": lambda: frame("quote.request"),
    "agreement": lambda: frame("agreement.accept"),
    "delivery": lambda: frame("delivery.produce"),
    "verification": lambda: [frame("verification.check"), load(d, "previews")],
    "wallet": lambda: [frame("org.capacity"), load(d, "books")["wallet0"]],
    "org": lambda: load(d, "books")["trial"],
    "alink": lambda: load(d, "controls")["methods"],
    "interoperability": lambda: [
        [x["client"], x["gateway"], x["replacement"]] for x in trades if not x["round"]
    ],
    "portable-recovery": lambda: [load(d, "loss"), frame("recovery.inspect")],
    "unscripted": lambda: trades[0],
    "earned-intelligence": lambda: [a, [x for x in trades if x["round"]]],
    "abft": lambda: [load(d, "reconstruction")["relationships"], load(d, "quorum")],
    "fairness": lambda: a["inclusion"],
    "operators": lambda: load(d, "operators"),
    "benchmark": lambda: load(d, "controls")["performance"],
}
print("REPLAY", topic, d)
print(json.dumps(choices[topic](), indent=2))
