"""ALink 0.3.0. TLS with pinned peers, signed requests, responses and resumable facts."""

import datetime as dt
import hashlib
import ipaddress
import json
import os
import re
import secrets
import socket
import sqlite3
import ssl
import time
from pathlib import Path

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

VERSION = "0.3.0"
BOUND = 65536
METHODS = ("link.negotiate", "service.quote")
EVENTS = (
    "agent",
    "offer",
    "quote",
    "intent",
    "obligation",
    "finality",
    "receipt",
    "revocation",
    "recovery",
)


def require(ok, reason="invalid ALink frame"):
    if not ok:
        raise ValueError(reason)


def encode(obj):
    def check(v, n):
        require(n <= 12)
        if type(v) == dict:
            for k, x in v.items():
                check(k, n + 1)
                check(x, n + 1)
        elif type(v) == list:
            for x in v:
                check(x, n + 1)
        elif type(v) == str:
            require(v.isascii() and v.isprintable())
        else:
            require(type(v) == int and 0 <= v < 2**53)

    check(obj, 0)
    return json.dumps(obj, separators=(",", ":"), sort_keys=True).encode()


def decode(data):
    require(0 < len(data) < BOUND)
    value = json.loads(data)
    require(data == encode(value), "non-canonical message")
    return value


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def public(key):
    return key.public_key().public_bytes_raw().hex()


def sign(sk, body):
    return dict(body=body, signature=sk.sign(encode(body)).hex())


def verify(packet, pk):
    require(type(packet) == dict and set(packet) == {"body", "signature"})
    require(re.fullmatch("[a-f0-9]{128}", packet["signature"]))
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(pk)).verify(
        bytes.fromhex(packet["signature"]), encode(packet["body"])
    )
    return packet["body"]


def issue(root, roles, domain=None):
    """Disposable test CA only. Production provisioning is outside this fixture."""
    require(
        len(set(roles)) == len(roles)
        and all(re.fullmatch("[A-Za-z0-9_-]{1,48}", r) and r != "lab" for r in roles)
    )
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    now = dt.datetime.now(dt.timezone.utc)
    ca = Ed25519PrivateKey.generate()
    name = lambda n: x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, n)])

    def certificate(n, key):
        b = (
            x509.CertificateBuilder()
            .subject_name(name(n))
            .issuer_name(name("lab"))
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=1))
            .not_valid_after(now + dt.timedelta(days=1))
        )
        b = b.add_extension(
            x509.BasicConstraints(ca=n == "lab", path_length=None), critical=True
        )
        if n != "lab":
            b = b.add_extension(
                x509.SubjectAlternativeName([x509.DNSName("localhost")]), False
            )
            b = b.add_extension(
                x509.ExtendedKeyUsage(
                    [ExtendedKeyUsageOID.SERVER_AUTH, ExtendedKeyUsageOID.CLIENT_AUTH]
                ),
                False,
            )
        return b.sign(ca, None)

    trust = certificate("lab", ca)
    group = dict(domain=domain or secrets.token_hex(32), peers={})
    for i, role in enumerate(roles):
        d = root / role
        d.mkdir(mode=0o700)
        tls = Ed25519PrivateKey.generate()
        key = Ed25519PrivateKey.generate()
        cert = certificate(role, tls)
        for f, blob in {
            "tls.pem": tls.private_bytes(
                ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()
            ),
            "tls.der": tls.private_bytes(
                ser.Encoding.DER, ser.PrivateFormat.PKCS8, ser.NoEncryption()
            ),
            "signer": key.private_bytes_raw(),
            "certificate.pem": cert.public_bytes(ser.Encoding.PEM),
            "certificate.der": cert.public_bytes(ser.Encoding.DER),
            "ca.der": trust.public_bytes(ser.Encoding.DER),
        }.items():
            with (d / f).open("xb") as out:
                os.fchmod(out.fileno(), 0o600)
                out.write(blob)
        group["peers"][role] = dict(
            key=public(key),
            cert=hashlib.sha256(cert.public_bytes(ser.Encoding.DER)).hexdigest(),
            price=300 + i * 10,
        )
    for role in roles:
        (root / role / "config.json").write_bytes(encode(dict(group, actor=role)))
    return group


def config(d):
    return decode(
        (d / "config.json").read_bytes()
    ), Ed25519PrivateKey.from_private_bytes((d / "signer").read_bytes())


def context(d, server):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(d / "certificate.pem", d / "tls.pem")
    ctx.load_verify_locations(cadata=(d / "ca.der").read_bytes())
    ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx


def request(c, k, peer, method, params):
    return sign(
        k,
        dict(
            version=VERSION,
            domain=c["domain"],
            actor=c["actor"],
            to=peer,
            method=method,
            params=params,
            id=secrets.token_hex(16),
            expires=int(time.time()) + 60,
        ),
    )


def validate(packet, c, cert):
    b = packet["body"]
    p = c["peers"][b["actor"]]
    require(p["cert"] == cert and b["to"] == c["actor"])
    verify(packet, p["key"])
    require(set(b) == set("actor domain expires id method params to version".split()))
    require(
        b["domain"] == c["domain"]
        and b["version"] == VERSION
        and re.fullmatch("[0-9a-f]{32}", b["id"])
    )
    now = int(time.time())
    require(now < b["expires"] <= now + 60)
    return b


def result(c, k, req, value):
    return sign(
        k,
        dict(
            version=VERSION,
            domain=c["domain"],
            actor=c["actor"],
            request=digest(req),
            expires=req["body"]["expires"],
            result=value,
        ),
    )


def accept(c, peer, req, packet):
    b = verify(packet, c["peers"][peer]["key"])
    require(
        set(b) == set("version domain actor request expires result".split())
        and b["domain"] == c["domain"]
        and b["actor"] == peer
        and b["version"] == VERSION
    )
    require(
        b["request"] == digest(req)
        and b["expires"] == req["body"]["expires"]
        and time.time() < b["expires"]
    )
    return b["result"]


def read(stream):
    with stream.makefile("rb") as f:
        raw = f.readline(BOUND + 1)
    require(raw.endswith(b"\n") and len(raw) <= BOUND)
    return decode(raw[:-1])


def send(stream, value):
    raw = encode(value)
    require(len(raw) < BOUND)
    stream.sendall(raw + b"\n")


def address(host, remote):
    ip = ipaddress.ip_address(host)
    require(
        ip.version == 4
        and (
            ip.is_loopback
            or (
                remote
                and any(
                    ip in ipaddress.ip_network(sub)
                    for sub in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
                )
            )
        ),
        "private endpoint required",
    )
    return str(ip)


def call(d, port, peer, method, params, host="127.0.0.1", remote=False, packet=None):
    c, k = config(d)
    req = packet or request(c, k, peer, method, params)
    with socket.create_connection((address(host, remote), port), timeout=4) as sock:
        with context(d, False).wrap_socket(sock, server_hostname="localhost") as stream:
            require(
                hashlib.sha256(stream.getpeercert(True)).hexdigest()
                == c["peers"][peer]["cert"]
            )
            send(stream, req)
            return accept(c, peer, req, read(stream))


def publish(d, kind, conversation, revision, payload, ttl=300):
    c, k = config(d)
    require(
        kind in EVENTS
        and len(conversation) == 64
        and type(revision) == int
        and revision > 0
    )
    return sign(
        k,
        dict(
            domain=c["domain"],
            version=VERSION,
            actor=c["actor"],
            kind=kind,
            conversation=conversation,
            revision=revision,
            payload=payload,
            expires=int(time.time()) + ttl,
        ),
    )


def fact(packet, c):
    v = verify(packet, c["peers"][packet["body"]["actor"]]["key"])
    require(
        set(v)
        == set(
            "actor conversation domain expires kind payload revision version".split()
        )
    )
    require(re.fullmatch("[0-9a-f]{64}", v["conversation"]))
    require(
        v["domain"] == c["domain"]
        and v["version"] == VERSION
        and v["kind"] in EVENTS
        and len(v["conversation"]) == 64
        and v["revision"] > 0
    )
    require(time.time() < v["expires"] <= time.time() + 600)
    return v


def dispatch(c, db, b):
    now = int(time.time())
    args = b["params"]
    db.execute("DELETE FROM nonce WHERE expires<=?", (now,))
    require(db.execute("SELECT count(*) FROM nonce").fetchone()[0] < 4096)
    db.execute("INSERT INTO nonce VALUES(?,?,?)", (b["actor"], b["id"], b["expires"]))
    method = b["method"]
    if method == "link.negotiate" and args == {}:
        return dict(version=VERSION)
    if method == "service.quote" and args == {"service": "layout"}:
        return dict(price=c["peers"][c["actor"]]["price"], service="layout")
    if method == "facts.append" and set(args) == {"fact"}:
        pkt = args["fact"]
        v = fact(pkt, c)
        require(v["actor"] == b["actor"])
        data = encode(pkt)
        require(len(data) <= 4096)
        row = db.execute(
            "SELECT revision,packet FROM facts WHERE actor=? AND cid=? AND kind=? ORDER BY revision DESC LIMIT 1",
            (b["actor"], v["conversation"], v["kind"]),
        ).fetchone()
        if row and row[1] == data:
            return dict(accepted=digest(pkt))
        require(not row or v["revision"] > row[0], "conflicting or outdated")
        require(db.execute("SELECT count(*) FROM facts").fetchone()[0] < 4096)
        db.execute(
            "INSERT INTO facts(actor,cid,kind,revision,packet) VALUES (?,?,?,?,?)",
            (b["actor"], v["conversation"], v["kind"], v["revision"], data),
        )
        return dict(accepted=digest(pkt))
    if (
        method == "events.read"
        and set(args) == {"after"}
        and type(args["after"]) == int
    ):
        rows = db.execute(
            "SELECT seq,packet FROM facts WHERE seq>? ORDER BY seq LIMIT 8",
            (args["after"],),
        ).fetchall()
        return dict(
            cursor=rows[-1][0] if rows else args["after"],
            facts=[decode(x[1]) for x in rows],
        )
    raise ValueError("operation not permitted")


def serve(d, host="127.0.0.1", remote=False, port=0):
    c, k = config(d)
    ctx = context(d, True)
    db = sqlite3.connect(d / "events.sqlite")
    db.executescript(
        "CREATE TABLE IF NOT EXISTS nonce(actor,id,expires,PRIMARY KEY(actor,id)); CREATE TABLE IF NOT EXISTS facts(seq INTEGER PRIMARY KEY,actor,cid,kind,revision,packet,UNIQUE(actor,cid,kind,revision));"
    )
    with socket.socket() as listener:
        listener.bind((address(host, remote), port))
        listener.listen(8)
        print(listener.getsockname()[1], flush=True)
        while True:
            sock, _ = listener.accept()
            with sock:
                sock.settimeout(3)
                try:
                    with ctx.wrap_socket(sock, server_side=True) as stream:
                        req = read(stream)
                        b = validate(
                            req, c, hashlib.sha256(stream.getpeercert(True)).hexdigest()
                        )
                        with db:
                            reply = dispatch(c, db, b)
                        send(stream, result(c, k, req, reply))
                except (
                    OSError,
                    KeyError,
                    IndexError,
                    TypeError,
                    ValueError,
                    sqlite3.Error,
                    InvalidSignature,
                    RecursionError,
                ):
                    continue


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--private-network", action="store_true")
    args = p.parse_args()
    serve(args.directory, args.host, args.private_network, args.port)
