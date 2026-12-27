from lab import *
import urllib.error


def run(order):
    clients = ["python", "typescript", "rust"]
    clients = clients[order:] + clients[:order]
    a = Lab("sdk" + str(order), clients=clients)
    try:
        a.setup("interop.py", {2: {"provide": False}})
        a.until(lambda: (a.mail / "ad-1").exists())
        for n in [0, 1]:
            task = [
                10 + n * 10,
                10 + n * 10,
                [[i, w * (n + 1), h * (n + 1), 0, 0] for i, w, h, _, _ in FIXTURE[2]],
            ]
            a.demand(0, goal(n, task))
            row = a.result(0, n)
            assert row["paid"] and row["sheets"] == 1
        a.until(lambda: a.synced(5))
        records = []
        http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for ordinal, rev in [(0, 2), (1, 3), (2, 4), (1, 5)]:
            wire = (a.roles[ordinal] / f"signed-{rev}.bcs").read_bytes()
            for failure, packet in [
                ("stale or duplicate", wire),
                (
                    "changed terms",
                    (
                        wire.replace(b"sheet.layout.v1", b"sheet.layout.v2")
                        if rev in [2, 4]
                        else wire[:-1] + bytes([wire[-1] ^ 1])
                    ),
                ),
            ]:
                assert packet != wire or failure == "stale or duplicate"
                request = urllib.request.Request(
                    "http://" + a.apis[0] + "/v1/transactions",
                    packet,
                    {"Content-Type": "application/x.libra2.signed_transaction+bcs"},
                )
                try:
                    http.open(request, timeout=5)
                except urllib.error.HTTPError as e:
                    records.append(
                        dict(
                            rev=rev,
                            case=failure,
                            status=e.code,
                            body=e.read().decode()[:320],
                        )
                    )
                else:
                    raise AssertionError("accepted altered or stale packet")
        assert a.synced(5)
        put(a.out / "rejections.json", records)
        p = a.finish()
        assert len(p["events"]) == 5 and len(p["terminal"]["paid"]) == 2
        print(clients, p["terminal"]["cash"], "PASS")
    finally:
        a.close()


if __name__ == "__main__":
    run(int(sys.argv[1]))
