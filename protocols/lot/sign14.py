"""Role-local chain-4 signing helper. No signer is exposed to the wire adapters."""

import sys, json
from pathlib import Path
from protocol import ABI, require

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "institution")]
from signer import (
    PrivateKey,
    SigningKey,
    AccountAddress,
    TransactionPayload,
    EntryFunction,
    ModuleId,
    RawTransaction,
    sign_institution_transaction,
    encode,
)


def main():
    p = json.loads(Path("policy").read_text())
    sk = PrivateKey(SigningKey(Path("secret").read_bytes()))
    sender = AccountAddress.from_key(sk.public_key())
    require(p["address"] == str(sender))
    for line in sys.stdin:
        op, args, seq, exp = json.loads(line)
        require(op in p["allow"] and seq < 128 and p["target"].endswith("::lot"))
        if op == "reserve":
            require(
                args[0] == p["wallet"]
                and args[4] in p["vendors"]
                and args[5] * args[6] + 80000 <= 500000
            )
            require(args[8] in p["consumers"])
        if op == "open":
            require(0 < args[1] <= 4000000 and args[2] >= 100000)
        raw = [encode(t, v) for t, v in zip(ABI[op], args, strict=True)]
        call = EntryFunction(ModuleId.from_str(p["target"]), op, [], raw)
        tx = RawTransaction(sender, seq, TransactionPayload(call), 200000, 100, exp, 4)
        print(
            json.dumps(
                dict(
                    tx=sign_institution_transaction(tx, sk).hex(),
                    args=[b.hex() for b in raw],
                )
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
