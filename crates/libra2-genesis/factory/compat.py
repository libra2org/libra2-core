"""Codec, signature and pin negatives are distinct from the live broadcast drills."""

from lab import *
from verify import reconcile
from libra2_sdk.transactions import SignedTransaction
from libra2_sdk.bcs import Deserializer
from libra2_sdk.genesis import native_message
import copy, hashlib


def run():
    records = []
    deployments = [
        sorted(p.parent for p in R.glob(f"sdk{i}-*/proof.json"))[-1] for i in range(3)
    ]
    for i, d in enumerate(deployments):
        assert reconcile(d, False)["consumed"] == 2
        config = read(d / "deployment.json")
        pin = read(d / "pin.json")
        different = read(deployments[(i + 1) % 3] / "deployment.json")
        assert config["anchor"]["chain"] == different["anchor"]["chain"] == 4
        pins = []
        for kind in ["waypoint", "chain 4 peer"]:
            alt = copy.deepcopy(config)
            if kind == "waypoint":
                alt["anchor"]["waypoint"] = different["anchor"]["waypoint"]
            else:
                alt = different
            assert digest("deployment", alt["anchor"]) != pin
            with tempfile.TemporaryDirectory(dir=V / "private") as tmp:
                temp = Path(tmp)
                put(temp / "pin.json", pin)
                put(temp / "deployment.json", alt)
                put(temp / "role.json", {"id": 0})
                for lane, cmd, reason in [
                    ("rust", [EXE, "watch"], b"pinned configuration"),
                    (
                        "python",
                        [sys.executable, "-B", os.environ["PYCLIENT"]],
                        b"ValueError: PIN",
                    ),
                    (
                        "typescript",
                        [os.environ["NODE"], os.environ["TSCLIENT"]],
                        b"Expected values to be strictly equal",
                    ),
                ]:
                    r = sp.run(cmd + [temp], capture_output=True, timeout=10)
                    assert r.returncode != 0 and reason in r.stderr, (
                        lane,
                        r.stderr[:350],
                    )
                    pins.append([lane, kind, "rejected before key use"])
        b = read(d / "proof.json")[0]
        paths = []
        txs = []
        for e in b["events"]:
            cmd, sigs = e["packet"]
            net, rev, actor, g, payer, end, action = cmd
            file = V / "private" / d.name / f"s{payer}" / f"signed-{rev}.bcs"
            data = file.read_bytes()
            h = hashlib.sha3_256
            assert (
                "0x"
                + h(h(b"LIBRA::Transaction").digest() + bytes(1) + data).hexdigest()
                == e["hash"]
            )
            signed = SignedTransaction.deserialize(Deserializer(data))
            msg = native_message(signed.transaction)
            assert signed.bytes() == data and signed.authenticator.verify(msg)
            assert not signed.authenticator.verify(msg[:-1] + bytes([msg[-1] ^ 1]))
            paths.append(file)
            txs.append(msg.hex())
            if rev == 1:
                continue
            key = b["terminal"]["members"][actor][
                "work" if "Deliver" in action else "buy"
            ]
            assert valid(key, "intent", cmd, sigs[0])
            for pos, value in [
                (0, digest("deployment", different["anchor"])),
                (3, g + 1),
                (5, end + 1),
            ]:
                wrong = copy.deepcopy(cmd)
                wrong[pos] = value
                assert not valid(key, "intent", wrong, sigs[0])
            wrong = copy.deepcopy(cmd)
            if "Open" in action:
                q, signature, t, _ = wrong[6]["Open"]
                pub = b["terminal"]["members"][q[4]]["work"]
                assert valid(pub, "quote", q, signature)
                q[9] += 1
                assert not valid(pub, "quote", q, signature)
            else:
                wrong[6]["Deliver"][2][0][2] += 1
            assert not valid(key, "intent", wrong, sigs[0])
        assert (
            json.loads(sp.check_output([os.environ["NODE"], F / "codec.cjs", *paths]))
            == txs
        )
        for p in (d / "mail").glob("ad-*"):
            ad, sig = read(p)
            key = b["terminal"]["members"][ad[3]]["work"]
            assert valid(key, "ad", ad, sig)
            for j in range(7):
                bad = list(ad)
                bad[j] = "misleading" if j < 2 else ad[j] + 1
                assert not valid(key, "ad", bad, sig)
        rejections = read(d / "rejections.json")
        assert all(e["status"] == 400 for e in rejections) and len(rejections) == 8
        records.append(
            dict(
                id=d.name,
                negative_pins=pins,
                matching_bcs=len(txs),
                signed_mutations="rejected",
                live_rejections=rejections,
            )
        )
    print(json.dumps(records))


if __name__ == "__main__":
    run()
