"""Fail closed if a downstream consumer cannot inspect the certified product.

The Market stores the complete rail witness. A missing receipt prevents local
use. It cannot cancel an already certified sale or re-open a terminal claim.
"""

from ledger21 import decode
from portable import verify
from policy import check, use_product


def inspect(raw, anchor, transaction, product, owner, library):
    if raw is None:
        return None
    check(type(raw) is bytes and 0 < len(raw) <= 8 * 1024 * 1024)
    proof = verify(
        raw,
        anchor["waypoint"],
        transaction,
        anchor["pin"],
        anchor["addresses"]["publisher"],
        library,
    )
    check(
        proof["method"] == "consume"
        and proof["sender"] == owner
        and proof["args"] == ["20" + anchor["pin"], "20" + product]
    )
    m = decode(proof["market"])
    check(m["pin"] == anchor["pin"])
    byid = {j["id"]: j for j in m["jobs"]}
    check(len(byid) == len(m["jobs"]) and product in byid)
    last = byid[product]
    check(last["stage"] == 3 and last["owner"] == owner)
    finish = byid[last["parent"]]
    return use_product(byid[finish["parent"]], finish, last)


def unavailable(root, anchor, product, tx, library):
    def read(raw, owner=product["owner"], ident=product["product"]):
        return inspect(raw, anchor, tx, ident, owner, library)

    # Withhold the entire transport copy. A retry fetches the ledger proof
    # from a different custody boundary, with no merchant journal attached.
    check(read(None) is None)
    raw = (root / "proofs" / (tx + ".bcs")).read_bytes()
    check(read(raw) == product)
    for args in [(raw[:-1],), (raw, "0" * 64), (raw, product["owner"], "0" * 64)]:
        try:
            read(*args)
        except ValueError:
            continue
        raise ValueError("unverified use")
    return dict(withheld=1, reconstructed=1, refused=3)
