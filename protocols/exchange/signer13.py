"""Offline transaction boundary. The caller never selects the module, sender or chain."""

import sys, json
from pathlib import Path

here = Path(__file__).resolve()
sys.path[:0] = [str(here.parents[1] / "institution"), str(here.parents[3] / "libra2-python-sdk")]
from signer import (
    encode,
    PrivateKey,
    SigningKey,
    AccountAddress,
    TransactionPayload,
    EntryFunction,
    ModuleId,
    RawTransaction,
    sign_institution_transaction,
)

ABI = dict(
    found="aluuuuuuu",
    catalog="aub",
    reserve="aubbaaauuuu",
    deliver="abbb",
    certify="abbbu",
    settle="abb",
    purchase="abbu",
    cancel="ab",
    restrict="a",
    vote="aua",
    succeed="au",
    close="",
)


def main():
    p = json.loads(Path("policy").read_bytes())
    op, args, seq, exp = json.load(sys.stdin)
    if op not in p["allow"] or seq >= 256 or not p["target"].endswith("::exchange"):
        raise ValueError("outside mandate")
    if op == "purchase" and not 0 < args[-1] <= 1200000:
        raise ValueError("customer limit")
    if op == "reserve" and args[0] != p["org"]:
        raise ValueError("wrong treasury")
    sk = PrivateKey(SigningKey(Path("secret").read_bytes()))
    sender = AccountAddress.from_key(sk.public_key())
    if str(sender) != p["address"]:
        raise ValueError("wrong signer")
    raw = [encode(t, v) for t, v in zip(ABI[op], args, strict=True)]
    call = EntryFunction(ModuleId.from_str(p["target"]), op, [], raw)
    tx = RawTransaction(sender, seq, TransactionPayload(call), 200000, 100, exp, 4)
    print(
        json.dumps(dict(tx=sign_institution_transaction(tx, sk).hex(), args=[a.hex() for a in raw]))
    )


if __name__ == "__main__":
    main()
