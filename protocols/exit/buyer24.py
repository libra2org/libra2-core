"""Original XXIV application: the XXIII private buyer with a 180 s signed-instruction life.
The longer life lets a withheld instruction be delivered after a later revocation."""

import os, time, hashlib
import sys; from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parent.parent / "standard"))
from effects import agree, proof, raw, check, commit
sys.path.insert(0, str(_P(__file__).resolve().parent.parent / "continuity"))
from worker import Participant, record, HOME, save, load
from channel import keyfile


class Customer(Participant):
    def state(self):
        m = super().state()
        if (HOME / "exclude.json").exists():
            omit = load("exclude.json")
            m["people"] = [p for p in m["people"] if p["id"] != omit]
        return m

    def send(self, key, op, *args):
        check(
            op == "backed"
            and key in self.paths
            and self.a[key.split("-")[1]] == args[1]
        )
        d = self.paths[key]
        check(d.joinpath("secret").is_file() and not (HOME / "intent.json").exists())
        # Discovery hints do not select the effect. Require authenticated bids, grant and terms.
        (HOME / "proofs").mkdir(exist_ok=True)
        hint = load(HOME / "boundary.json")
        v, m = proof(HOME, self.c, hint)
        check(v["function"] in ("bid", "suspend") and len(m["bids"]) == 2)
        now = int(self.read("")["ledger_timestamp"]) // 1000000
        seq = int(self.read("/accounts/0x" + self.a[key])["sequence_number"])
        check(
            seq == 1
            and int(
                self.read(
                    "/accounts/0x"
                    + self.a[key]
                    + "/balance/0x1::libra2_coin::Libra2Coin"
                )
            )
            >= 1000000
        )
        fee, lot = divmod(args[6], 6)
        goal = load("need.json")
        check((lot, args[3], args[4]) == (goal["lot"], goal["a"], goal["b"]))
        t = dict(
            profile="ALink/23-candidate",
            pin=self.pin,
            publisher=self.a["publisher"],
            version=v["version"],
            time=now,
            expiry=now + 180,
            sequence=seq,
            root=self.id,
            worker=self.a[key],
            seller=args[1],
            price=args[2],
            a=args[3],
            b=args[4],
            lot=lot,
            preferred=args[5],
            fee=fee,
            id=args[0],
        )
        e = agree(m, t)
        check(
            e["args"] == [self.pin, *args]
            and e["lock"] <= min(goal["local"], goal["value"]) - 20000
        )
        fold = lambda b: hashlib.sha3_256(b).digest()
        data = bytes.fromhex(raw(e))
        from custody import hold

        hold(HOME / "one-use.db", m, t, commit(e))
        sk = keyfile(d / "secret")
        pk = sk.public_key().public_bytes_raw()
        check(fold(pk + b"\0").hex() == t["worker"])
        blob = (
            data
            + b"\0\x20"
            + pk
            + b"\x40"
            + sk.sign(fold(b"LIBRA::RawTransaction") + data)
        )
        h = fold(fold(b"LIBRA::Transaction") + b"\0" + blob).hex()
        record(
            "exposure",
            job=t["id"],
            price=t["price"],
            ceiling=fee,
            total=e["lock"],
            lot=lot,
            preferred=t["preferred"],
        )
        save("intent.json", dict(h=h, t=t, commitment=commit(e), before=hint))
        with (HOME / "queued").open("xb") as f:
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
        (HOME / "queued").rename(HOME / "submit")
        time.sleep(65)
        raise TimeoutError("uncertain")


if __name__ == "__main__":
    Customer().customer()
