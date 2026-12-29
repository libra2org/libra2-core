"""Generate the ALink 0.5 method catalogue and validate the closed record grammar."""

import json
from pathlib import Path

PATH = Path(__file__).with_name("spec.json")
# A field followed by ! denotes a signed fact. No arbitrary fields are permitted.
METHODS = {
    "link.negotiate": ("buyer", "gateway", "versions", "version profile limit"),
    "agent.describe": ("buyer", "gateway", "", "agent authority"),
    "org.capacity": (
        "buyer",
        "wallet",
        "seller",
        "remaining vendor review reserve held gas obligations",
    ),
    "capability.publish": ("provider", "directory", "!descriptor", "registered"),
    "service.evaluate": ("buyer", "provider", "skill input", "!sample"),
    "market.discover": ("buyer", "directory", "skill", "descriptors"),
    "market.demand": ("buyer", "customer", "", "!demand|decline"),
    "market.relay": ("gateway", "service", "!request", "nested"),
    "quote.request": ("buyer", "provider", "!demand", "!quote"),
    "agreement.accept": ("buyer", "provider", "quote bid", "!agreement"),
    "intent.authorize": ("buyer", "wallet", "agreement demand", "!ticket"),
    "intent.broadcast": (
        "economic signer",
        "broadcaster",
        "packet seq op exp",
        "role sender sequence hash version function args gas success bytes ms expiration status",
    ),
    "intent.submit": ("buyer", "relay", "!ticket", "status version"),
    "delivery.produce": ("buyer", "provider", "agreement demand", "!delivery"),
    "delivery.consume": (
        "buyer",
        "customer",
        "agreement demand delivery",
        "buyer benefit sale saved id",
    ),
    "verification.check": ("buyer", "reviewer", "agreement demand delivery", "!check"),
    "settlement.replay": ("buyer", "relay", "!ticket", "rejected"),
    "receipt.events": ("buyer", "gateway", "cursor", "events"),
    "evidence.lookup": ("buyer", "observer", "!ticket", "stage terms id"),
    "recovery.activate": ("buyer", "spare", "!ticket", "disconnect"),
    "recovery.inspect": ("buyer", "observer", "!ticket", "!observation|status"),
    "org.exercise": ("pilot", "trial council", "op ok", "done"),
}
OFFER = "id buyer seller stock price fee due skill criterion"
OBJECTS = dict(
    descriptor="version categories issuer payout chain input output capacity concurrency deadline price assurance confidentiality retention refund dispute verification resources revocation license",
    demand="nonce buyer items budget minimum deadline repeat unit",
    quote=OFFER,
    agreement=OFFER,
    ticket="buyer id owner terms spare amount generation",
    delivery="id result tokens micros",
    check="id saved hash",
    observation="id status artifact seats",
    sample="result tokens micros skill price job",
)


def matches(shape, x):
    if "|" in shape:
        return any(matches(s, x) for s in shape.split("|"))
    if shape == "nested":
        return type(x) is dict
    if type(x) is not dict:
        return False
    if shape.startswith("!"):
        if set(x) != {"body", "signature"}:
            return False
        if shape == "!request":
            return matches("actor domain expires id method params to version", x["body"])
        return (
            matches("actor domain expires kind data", x["body"])
            and x["body"]["kind"] == shape[1:]
            and matches(OBJECTS[shape[1:]], x["body"]["data"])
        )
    return set(x) == set(shape.split())


def schema(m, p, reply=False):
    if m not in METHODS or not matches(METHODS[m][3 if reply else 2], p):
        raise ValueError("wrong shape " + m)


def generate():
    catalog = {}
    for m, (caller, endpoint, params, result) in METHODS.items():
        catalog[m] = dict(
            caller=caller,
            endpoint=endpoint,
            input=params,
            output=result,
            auth="pinned mTLS and Ed25519",
            scope="bound lane and deployment",
            idempotency="actor plus request ID and digest",
            retry=(
                "reconcile ticket first"
                if m
                in ("intent.authorize", "intent.submit", "intent.broadcast", "delivery.consume")
                else "identical live frame only"
            ),
            error="disconnect or signed error, never release exposure",
            evidence="digest of signed request in signed response",
            positive=dict(method=m, required=params),
            negative=dict(method=m, params=dict(extra=1)),
        )
    return dict(
        version="0.5.0",
        profile="AgentExchange",
        wire="ASCII canonical JSON sorted keys, no whitespace, uint53, LF, 65536 bytes including LF, depth 32",
        grammar="Exact space-delimited fields. ! denotes signed object. | separates alternatives. nested carries the underlying method response. disconnect has no frame.",
        objects=OBJECTS,
        methods=catalog,
        skills=dict(
            cut="items and stock, integers 1..100 -> bins in stock order then new stock",
            inspect="items stock bins -> additional bars",
            batch="half-open interval within 0..1000000 -> sum of squares modulo 997 per term",
            schedule="durations -> shortest-first permutation",
            extract="text -> integer price limit",
        ),
        routes=dict(
            local="one command array [method,params] on stdin returns [request,response] or gateway supervisor stream",
            remote="buyer signs params {peer,input} to gateway, gateway signs market.relay carrying full request, returns {pair:[request,response]}",
        ),
    )


if __name__ == "__main__":
    PATH.write_text(json.dumps(generate(), indent=2) + "\n")
