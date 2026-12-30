"""Compare all three complete signed BCS transactions. Disposable key only."""

from common import *
import tempfile
from nacl.signing import SigningKey

with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    sk = SigningKey.generate()
    (d / "secret").write_bytes(bytes(sk))
    addr = "0x" + hashlib.sha3_256(bytes(sk.verify_key) + b"\0").hexdigest()
    c = dict(
        port=1,
        fixture=True,
        ops=["inspect", "exercise", "order", "settle"],
        address=addr,
        units=10000,
        pin="88" * 32,
        target="0x" + "77" * 32 + "::lot",
    )
    save(d / "mandate.json", c)
    for op, args in zip(
        c["ops"],
        [
            [4, "aa" * 32, 35],
            [7, 1, "bb" * 32],
            [11, 1, 5, 2, 340000, 8000, "cc" * 32],
            [6, 511],
        ],
    ):
        replies = []
        for lang, cmd in cmds().items():
            for pin in [c["pin"], "ff" * 32]:
                q = dict(pin=pin, fixture=True, op=op, args=args)
                p = sp.run(
                    cmd,
                    cwd=d,
                    input=json.dumps(q),
                    text=True,
                    capture_output=True,
                    env=dict(
                        os.environ,
                        PYTHONPATH=str(ROOT / "libra2-python-sdk"),
                        NODE_OPTIONS="",
                    ),
                )
                if pin == c["pin"]:
                    require(p.returncode == 0, p.stderr[-420:])
                    replies.append(bytes.fromhex(p.stdout.strip()))
                else:
                    require(p.returncode != 0)
        require(len(set(replies)) == 1)
        print(op, len(replies), "equal, rejected foreign pin")

# Exercise the independent wire client and the replay cache against a real TLS peer.
import socket, uuid, ssl, http.client

sys.path.insert(0, str(HERE.parent / "independent"))
from federation import issue
from cryptography.x509 import load_der_x509_certificate
from cryptography.hazmat.primitives.serialization import Encoding

with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp) / "peers"
    peers = issue(d, ["buyer", "peer"])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    for n in peers["peers"]:
        peers["peers"][n].update(host="127.0.0.1", port=port)
    for n in peers["peers"]:
        save(
            d / n / "operator.json",
            dict(
                name=n,
                roles=["buyer", "peer"],
                peers=peers["peers"],
                pin=peers["domain"],
            ),
        )
        (d / n / "export").mkdir()
    env = dict(os.environ, NODE_OPTIONS="")
    node = env["NODE"]
    p = sp.Popen(
        [
            node,
            "--input-type=module",
            "-e",
            f'import {{serve}} from "{(HERE/"link.mjs").as_uri()}";serve(q=>({{tick:Date.now()}})).on("listening",()=>console.log("ready"))',
        ],
        cwd=d / "peer",
        env=env,
        stdout=sp.PIPE,
    )
    try:
        require(p.stdout.readline().strip() == b"ready")
        base = d / "buyer"
        answer = sp.check_output(
            [node, HERE / "reference.mjs", "peer"], cwd=base, env=env
        )
        require(json.loads(answer)["b"]["from"] == "peer")
        ctx = ssl.create_default_context(
            cadata=load_der_x509_certificate((base / "ca.der").read_bytes())
            .public_bytes(Encoding.PEM)
            .decode()
        )
        ctx.load_cert_chain(base / "certificate.pem", base / "tls.pem")
        key = SigningKey((base / "signer").read_bytes())

        def post(b):
            raw = json.dumps(b, separators=(",", ":")).encode()
            conn = http.client.HTTPSConnection(
                "localhost", port, context=ctx, timeout=5
            )
            conn.request(
                "POST", "/alink", json.dumps(dict(b=b, s=key.sign(raw).signature.hex()))
            )
            res = conn.getresponse()
            item = res.status, res.read()
            conn.close()
            return item

        q = dict(
            version="1.0.0-rc.1",
            mandate=1,
            generation=1,
            pin=peers["domain"],
            id=str(uuid.uuid4()),
            exp=int(time.time() * 1000) + 10000,
            method="link.negotiate",
            to="peer",
            data={},
        )
        q["from"] = "buyer"
        first = post(q)
        require(first[0] == 200 and first == post(q))
        for change in (
            dict(version="0.7.0"),
            dict(generation=0),
            dict(mandate=0),
            dict(pin="00" * 32),
            dict(exp=1),
            dict(data=dict(other=3)),
            {"from": "peer"},
            dict(data="x" * 33000),
        ):
            require(post(dict(q, **change))[0] == 403)
        print("mutual TLS, reference client, idempotence and eight rejections passed")
    finally:
        p.terminate()
        p.wait()

for lang, command in participants().items():
    for row, expected in load(HERE / "vectors.json") + [
        ["sell 0 220000 1 0", "downgrade"]
    ]:
        result = sp.run(
            command
            + ["0.9.0" if expected == "downgrade" else "1.0.0-rc.1"]
            + row.split(),
            capture_output=True,
            timeout=15,
        )
        if type(expected) == int:
            require(
                result.returncode == 0 and int(result.stdout) == expected,
                (lang, row, result.stderr[-200:]),
            )
        else:
            require(result.returncode != 0, (lang, row))
    print(lang, "market decisions conform")
