"""Emit ALink v2 LAB method schemas and examples using JSON Schema 2020-12.

Run python contract.py > /private/path/catalog.json. Values in examples are
shape fixtures. The signed vectors and conformance program exercise real calls.
"""
import json

from alink.v2 import BACKEND, READ, WRITES

HASH = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
ID = {"type": "string", "pattern": "^[a-zA-Z0-9._-]{1,96}$"}
STR = {"type": "string"}
NAT = {"type": "integer", "minimum": 0, "maximum": 2**53-1}
PRICE = {**NAT, "minimum": 1}
BOOL = {"type": "boolean"}
OBJ = {"type": "object"}
ARRAY = {"type": "array"}
TX = {"type": "string", "pattern": "^0x[0-9a-f]{64}$"}
MAYBE = {"type": ["string", "null"]}
CID = {"intent_id": HASH}
QID = {"quote_id": HASH}
STATUS = dict(CID, status=STR)
PARTIES = {"alias": ID, "public_key": HASH, "deployment": STR, "status": STR, "methods": ARRAY}
HELLO = dict(protocol=STR, version=STR, deployment=STR, profiles=ARRAY, methods=ARRAY)
PROOF = dict(actor=ID, expires=NAT, signature={"type":"string", "pattern":"^[0-9a-f]{128}$"})
ORDER = dict(QID, buyer=ID, provider=ID, offer_id=HASH, price=PRICE, category=ID, expires=NAT, job=OBJ)
RECEIPT = dict(status=STR, statement=OBJ, certificate=OBJ)
CHAIN = dict(chain_id=NAT, epoch=STR, ledger_version=STR, assurance=STR, finality_verified=BOOL)
NATIVE = dict(tx_hash=TX, revision={**PRICE, "maximum":256}, native_pin=HASH)
CATALOG = {}


def obj(shape):
    return {"type":"object", "properties":shape, "required":list(shape), "additionalProperties":False}


def variants(shapes):
    return {"oneOf":[obj(s) for s in shapes]} if type(shapes) is tuple else obj(shapes)


def entry(names, args, output, actor="admitted", retry="read"):
    for op in names.split():
        CATALOG[op] = {"params": variants(args), "result": variants(output), "role":actor, "retry":retry}


entry("link.discover link.capabilities", {}, HELLO)
entry("link.negotiate", {"versions":{**ARRAY, "contains":{"const":"0.2.0"}}}, HELLO)
entry("link.health", {}, dict(version=STR,status=STR))
entry("agent.describe agent.authenticate agent.capabilities agent.status", {}, PARTIES)
entry("agent.resolve", {"alias":ID}, PARTIES)
entry("message.send", dict(request_id=ID, recipient=ID, text=STR), dict(message_id=HASH,status=STR),
      "buyer/supplier", "actor + request_id")
entry("message.ack", dict(message_id=HASH), dict(message_id=HASH,status=STR), "recipient", "message_id")
entry("message.list", {}, dict(messages=ARRAY,cursor=NAT))
entry("message.subscribe", {"cursor":NAT}, dict(messages=ARRAY,cursor=NAT))
entry("service.publish", dict(category=ID,price=PRICE,request_id=ID,expires=NAT), dict(offer_id=HASH),
      "provider", "provider + request_id")
entry("service.discover", dict(category=ID), dict(offers=ARRAY))
entry("service.quote", dict(offer_id=HASH,job=OBJ,request_id=ID), ORDER, "buyer/planner", "buyer + request_id")
entry("service.list", ({}, {"cursor":NAT}), dict(orders=ARRAY,cursor={"type":["integer","null"]}))
entry("service.accept", QID, dict(QID,status=STR), "buyer", "quote_id")
entry("service.decline", QID, dict(QID,status=STR), "provider", "quote_id")
entry("service.deliver", dict(QID,artifact=OBJ), dict(QID,status=STR), "provider", "quote_id + artifact")
entry("service.verify", dict(QID,valid=BOOL), dict(QID,status=STR), "auditor", "quote_id + decision")
entry("wallet.describe", {}, dict(owner=ID,asset=ID,scope=STR,deployment=STR,native_finality=BOOL), "buyer")
entry("wallet.balance", {}, dict(asset=ID,settled=NAT,locked=NAT,policy_available=NAT,mandate=OBJ,height=NAT),
      "buyer/planner")
entry("wallet.mandate", {}, dict(mandate=OBJ), "buyer/planner")
entry("wallet.exposure", {}, dict(asset=ID,locked=NAT,policy_available=NAT), "buyer")
entry("wallet.obligations", {}, dict(pending=MAYBE,locked=NAT), "buyer")
SIM = dict(terms=OBJ,authorized=BOOL,verified=BOOL,affordable=BOOL)
entry("intent.simulate", QID, SIM, "buyer/planner")
entry("intent.prepare", QID, (dict(CID,intent=OBJ),SIM), "buyer/planner", "quote_id")
entry("intent.authorize", dict(CID,proof=obj(PROOF)), (dict(STATUS,expires=NAT), STATUS), "buyer", "intent_id")
entry("intent.commit", CID, RECEIPT, "buyer", "intent_id")
entry("intent.cancel", dict(CID,proof=obj(PROOF)), STATUS, "buyer", "intent_id")
entry("intent.status settlement.status intent.reconcile", CID, dict(STATUS,native_finality=BOOL,scope=STR), "buyer")
entry("receipt.get", CID, RECEIPT, "buyer/planner")
entry("receipt.verify", CID, dict(valid=BOOL,scope=STR,native_finality=BOOL), "buyer/planner")
entry("receipt.subscribe", {"cursor":NAT}, dict(cursor=NAT,events=ARRAY), "buyer")
entry("ledger.audit", {}, dict(balances=OBJ,height=NAT,head=HASH,supply=NAT,pending=MAYBE,native_finality=BOOL), "buyer")
entry("consensus.status consensus.epoch consensus.committee consensus.finality", {},
      dict(epoch={"type":"null"},scope=STR,native_finality=BOOL,committee=OBJ,head=HASH,height=NAT), "buyer")
entry("native.network", {}, dict(CHAIN,block_height=STR,ledger_timestamp=STR), "buyer")
OBS = dict(CHAIN,tx_hash=TX,status=STR)
entry("native.observe", {"tx_hash":TX}, (OBS,dict(OBS,version=STR,accumulator_root_hash=TX,gas=OBJ)), "buyer")
entry("native.relay", dict(NATIVE,bcs_sha256=HASH,proof=obj(PROOF)),
      dict(status=STR,tx_hash=TX,revision=PRICE,finality_verified=BOOL,assurance=STR), "buyer", "signed bytes")
entry("native.verify", NATIVE, dict(NATIVE,version=STR,waypoint=STR,status=STR,chain_id=NAT,assurance=STR,
                                    verified_by=STR,finality_verified=BOOL), "buyer")


def example(schema):
    if "oneOf" in schema:
        return example(schema["oneOf"][0])
    if "properties" in schema:
        return {k: example(v) for k,v in schema["properties"].items()}
    if "pattern" in schema:
        if schema == ID:
            return "supplier"
        return ("0x" if schema == TX else "") + "a" * (128 if "{128}" in schema["pattern"] else 64)
    if "contains" in schema:
        return [schema["contains"]["const"]]
    return {"string":"hello", "integer":3, "array":[], "boolean":True, "object":{"n":1}}.get(str(schema["type"]))


def export():
    if CATALOG.keys() != READ | WRITES | BACKEND:
        raise ValueError("contract coverage")
    result = {}
    for op, row in CATALOG.items():
        params = example(row["params"])
        if op == "service.publish":
            params.update(category="layout", expires=350)
        if op in ("intent.authorize","intent.cancel","native.relay"):
            params["proof"].update(actor="buyer",expires=310)
        result[op] = dict(row, example=params, negative=dict(params, unexpected=True))
    return result


if __name__ == "__main__":
    print(json.dumps(export(), sort_keys=True, indent=2))
