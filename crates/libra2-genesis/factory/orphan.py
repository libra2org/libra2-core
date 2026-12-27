"""Cold start of a refund-only role. Never accepts a new order."""

from wire import Wallet, digest, put, sys, time


def recover(d):
    wallet = Wallet(d)
    book = wallet.watch()
    q = book["active"]
    if q and wallet.id not in (q[3], q[4]):
        first = wallet.now
        while wallet.now < max(first + 500000, q[10]):
            time.sleep(0.2)
            book = wallet.watch()
        if book["active"] == q:
            rev = wallet.broadcast({"Expire": digest("quote", q)})
            wallet.watch(rev)
            assert wallet.book["escrow"] == 0
    put(
        wallet.d / "recovered.report",
        dict(actor=wallet.id, revision=wallet.book["rev"]),
    )
    time.sleep(120)


if __name__ == "__main__":
    recover(sys.argv[1])
