"""Mutual TLS and generation pinning over in-memory BIOs. No listening socket."""

import hashlib
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile


def check(ok, message):
    if not ok:
        raise ValueError(message)


def endpoint(path, server, identity, name):
    protocol = ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT
    context = ssl.SSLContext(protocol)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cafile=str(path / "root.pem"))
    if identity:
        context.load_cert_chain(path / (identity + ".pem"), path / (identity + ".key"))
    source, sink = ssl.MemoryBIO(), ssl.MemoryBIO()
    session = context.wrap_bio(
        source, sink, server_side=server, server_hostname=None if server else name
    )
    return session, source, sink


def tls(path, peer, expected, name="custody.example.invalid"):
    client, ci, co = endpoint(path, False, peer, name)
    server, si, so = endpoint(path, True, "custody", None)
    ready = set()
    for _ in range(16):
        for channel, outgoing, incoming in [(client, co, si), (server, so, ci)]:
            try:
                channel.do_handshake()
                ready.add(channel)
            except ssl.SSLWantReadError:
                pass
            if outgoing.pending:
                incoming.write(outgoing.read())
        if len(ready) == 2:
            break
    check(len(ready) == 2, "handshake")
    for channel, seat, pin in [
        (client, "custody", "custody"),
        (server, "plant", expected),
    ]:
        observed = channel.getpeercert()
        check(("URI", "urn:libra2:090:" + seat) in observed["subjectAltName"], "role")
        wanted = ssl.PEM_cert_to_DER_cert((path / (pin + ".pem")).read_text())
        check(
            hashlib.sha256(wanted).digest()
            == hashlib.sha256(channel.getpeercert(binary_form=True)).digest(),
            "retired identity",
        )
    check(client.version() == server.version() == "TLSv1.3", "transport version")
    receipt = b"LIBRA2/090/qualification/probe"
    check(client.write(receipt) == len(receipt), "test write")
    si.write(co.read())
    check(server.read(128) == receipt, "test read")


def run():
    if not shutil.which("openssl") or not ssl.HAS_TLSv1_3:
        return {"status": "BLOCKED", "reason": "TLS 1.3 test toolkit unavailable"}
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)

        def openssl(*args):
            subprocess.run(
                ["openssl", *args],
                cwd=folder,
                check=True,
                capture_output=True,
                timeout=12,
            )

        flags = ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes"]
        openssl(
            "req",
            "-x509",
            "-new",
            *flags,
            "-keyout",
            "root.key",
            "-out",
            "root.pem",
            "-days",
            "1",
            "-subj",
            "/CN=Temporary Offline Test Root",
            "-addext",
            "basicConstraints=critical,CA:TRUE",
            "-addext",
            "keyUsage=critical,keyCertSign,cRLSign",
        )
        for serial, identity in enumerate(
            ["custody", "plant", "rotated", "foreign"], 1
        ):
            role = "plant" if identity == "rotated" else identity
            purpose = "serverAuth" if role == "custody" else "clientAuth"
            (folder / "ext").write_text(
                f"basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage={purpose}\nsubjectAltName=DNS:{role}.example.invalid,URI:urn:libra2:090:{role}\n"
            )
            openssl(
                "req",
                "-new",
                *flags,
                "-keyout",
                identity + ".key",
                "-out",
                "request.csr",
                "-subj",
                "/CN=" + role,
            )
            openssl(
                "x509",
                "-req",
                "-in",
                "request.csr",
                "-CA",
                "root.pem",
                "-CAkey",
                "root.key",
                "-set_serial",
                str(serial),
                "-days",
                "1",
                "-extfile",
                "ext",
                "-out",
                identity + ".pem",
            )
        tls(folder, "plant", "plant")
        tls(folder, "rotated", "rotated")
        refused = []
        for reason, args in [
            ("missing certificate", (None, "plant")),
            ("wrong role", ("foreign", "foreign")),
            ("wrong server", ("plant", "plant", "wrong.example.invalid")),
            ("retired key", ("plant", "rotated")),
        ]:
            try:
                tls(folder, *args)
            except (ssl.SSLError, ValueError):
                refused.append(reason)
                continue
            raise ValueError("bad peer accepted")
    return dict(
        status="PASS",
        scope="Local ephemeral plant and custody test only",
        network=False,
        transport="TLSv1.3 mutual authentication",
        rotations=1,
        refused=refused,
    )
