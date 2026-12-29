"""Offline disposable signer. One fixed role and deployment per directory."""

import json, sys, os
from pathlib import Path
from nacl.signing import SigningKey
from libra2_sdk.ed25519 import PrivateKey
from libra2_sdk.account_address import AccountAddress
from libra2_sdk.bcs import Serializer
from libra2_sdk.transactions import EntryFunction, ModuleId, TransactionPayload
from libra2_sdk.agent_org import sign_institution_transaction
from libra2_sdk.transactions import RawTransaction

SCHEMA = dict(
    create="bluuuuu",
    propose="auuuabu",
    reject="au",
    ratify="au",
    grant="auuauuuu",
    revoke="au",
    offer="aubauu",
    reserve="aubuuu",
    verify="abb",
    approve="abb",
    pay="abub",
    settle="ab",
    quarantine="ab",
    expire="ab",
    transfer="au",
    publish_package_txn="bx",
)
ROLES = dict(
    founder=["create", "offer", "propose", "ratify", "revoke", "reserve", "pay", "expire"],
    controller=["propose", "grant", "revoke", "approve"],
    guardian=["ratify", "quarantine", "reject"],
    planner=["offer"],
    verifier=["verify"],
    procA=["reserve"],
    procB=["reserve"],
    buyer=["pay"],
    relay=["expire", "settle"],
    publisher=["publish_package_txn"],
    seed=["transfer"],
)


def encode(t, v):
    s = Serializer()
    if t == "u":
        s.u64(v)
    elif t == "a":
        s.struct(AccountAddress.from_str_relaxed(v))
    elif t == "l":
        s.sequence([AccountAddress.from_str_relaxed(a) for a in v], Serializer.struct)
    elif t == "x":
        s.sequence([bytes.fromhex(a[2:]) for a in v], Serializer.to_bytes)
    else:
        s.to_bytes(bytes.fromhex(v.removeprefix("0x")))
    return s.output()


def main():
    req = json.loads(sys.stdin.buffer.read(65537))
    p = Path("identity.json")
    if req["mode"] == "new":
        with p.open("x") as f:
            json.dump(dict(role=req["role"], pin=req["pin"]), f)
        if req["role"] != "seed":
            with Path("secret").open("xb") as f:
                f.write(bytes(SigningKey.generate()))
    policy = json.loads(p.read_bytes())
    if policy["pin"] != req["pin"]:
        raise ValueError("wrong deployment")
    role = policy["role"]
    sk = PrivateKey(
        SigningKey(
            Path("keys").read_bytes()[128:] if role == "seed" else Path("secret").read_bytes()
        )
    )
    sender = AccountAddress.from_key(sk.public_key())
    if req["mode"] == "new":
        return str(sender)
    target, op, args = req["target"], req["op"], req["args"]
    if op not in ROLES.get(role, []):
        raise ValueError("role")
    if role == "seed":
        if args[1] != 80_000_000 or req["seq"] >= 32:
            raise ValueError("lab sponsorship")
        target = "0x1::libra2_account"
    elif role == "publisher":
        if req["seq"] != 0:
            raise ValueError("immutable")
        target = "0x1::code"
    else:
        binding = Path("module")
        if not binding.exists():
            with binding.open("x") as f:
                f.write(target)
        if binding.read_text() != target or not target.endswith("::agent_org"):
            raise ValueError("wrong package")
        if role == "buyer" and (
            args != json.loads(Path("permit").read_bytes())
            or not 0 < args[2] <= 300
            or req["seq"] >= 4
        ):
            raise ValueError("buyer limits")
    raw = [encode(t, v) for t, v in zip(SCHEMA[op], args, strict=True)]
    payload = TransactionPayload(EntryFunction(ModuleId.from_str(target), op, [], raw))
    tx = RawTransaction(sender, req["seq"], payload, 200000, 100, req["exp"], 4)
    return dict(tx=sign_institution_transaction(tx, sk).hex(), args=[x.hex() for x in raw])


if __name__ == "__main__":
    os.umask(0o077)
    print(json.dumps(main()))
