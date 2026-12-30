"""ALink workshop frames. Caller supplies local method dispatch, never a signing RPC."""

import datetime
import hashlib
import http.client
import http.server
import json
import os
import re
import secrets
import ssl
import threading
import time
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey as Key,
    Ed25519PublicKey,
)
from cryptography.x509.oid import NameOID

V = "1.0.0-rc.2"


def require(test, msg="DENIED"):
    if not test:
        raise ValueError(msg)


def encode(v):
    return json.dumps(v, separators=(",", ":"), ensure_ascii=True).encode()


def digest(data):
    return hashlib.sha256(data if isinstance(data, bytes) else encode(data)).hexdigest()


def save(name, payload):
    path = Path(name)
    temp = path.with_suffix(".saving")
    with temp.open("wb") as f:
        f.write(encode(payload))
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)


def load(name):
    return json.loads(Path(name).read_bytes())


def word(v, n=32):
    require(isinstance(v, str) and len(v) == 2 * n and re.fullmatch("[0-9a-f]+", v))
    return bytes.fromhex(v)


def uint(s):
    require(
        isinstance(s, str)
        and re.fullmatch("0|[1-9][0-9]{0,19}", s)
        and int(s) < 1 << 64
    )
    return int(s)


def keyfile(path):
    p = Path(path)
    if not p.exists():
        with p.open("xb") as f:
            f.write(Key.generate().private_bytes_raw())
    return Key.from_private_bytes(p.read_bytes())


def public(sk):
    return sk.public_key().public_bytes_raw().hex()


def port(url):
    require(re.fullmatch(r"https://127\.0\.0\.1:[0-9]{1,5}", url))
    p = uint(url.rsplit(":", 1)[1])
    require(1024 <= p <= 65535)
    return p


def check(raw, pin, to):
    a = json.loads(raw)
    require(
        type(a) == list and 8 <= len(a) <= 96 and len(raw) <= 32768 and encode(a) == raw
    )
    require(
        all(
            isinstance(x, str) and re.fullmatch(r"[\x20-\x21\x23-\x5b\x5d-\x7e]*", x)
            for x in a
        )
    )
    require(a[:2] == [V, pin] and a[3] == to)
    word(a[4], 16)
    require(int(time.time()) <= uint(a[5]) <= int(time.time()) + 60, "STALE")
    Ed25519PublicKey.from_public_bytes(word(a[2])).verify(
        word(a[-1], 64), encode(a[:-1])
    )
    return a[:-1]


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    slots = threading.BoundedSemaphore(8)

    def process_request(self, request, client_address):
        if not self.slots.acquire(False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(6)
            with self.tls.wrap_socket(request, server_side=True) as sock:
                self.finish_request(sock, client_address)
        except (OSError, ssl.SSLError):
            pass
        finally:
            self.shutdown_request(request)
            self.slots.release()


class Channel:
    def __init__(self, pin, handler, sk=None):
        self.pin = pin
        self.sk = sk or keyfile("channel")
        self.key = public(self.sk)
        self.dispatch = handler
        self.lock = threading.Lock()
        self.home = Path("frames")
        self.home.mkdir(exist_ok=True)
        self.count = 0
        me = self

        class Peer(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                try:
                    require(
                        self.path == "/alink"
                        and self.headers.get_content_type() == "application/json"
                    )
                    require(
                        not self.headers.get("Transfer-Encoding")
                        and len(self.headers.get_all("Content-Length", [])) == 1
                    )
                    n = uint(self.headers.get("Content-Length"))
                    require(0 < n <= 32768)
                    data = self.rfile.read(n)
                    require(len(data) == n)
                    answer = me.answer(data)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(answer)))
                    self.end_headers()
                    self.wfile.write(answer)
                except Exception:
                    self.send_error(403)

        if not Path("leaf.pem").exists():
            k = keyfile("tls-key")
            name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
            t = datetime.datetime.now(datetime.timezone.utc)
            cert = (
                x509.CertificateBuilder()
                .subject_name(name)
                .issuer_name(name)
                .public_key(k.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(t - datetime.timedelta(minutes=2))
                .not_valid_after(t + datetime.timedelta(days=1))
                .sign(k, None)
            )
            Path("leaf.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
            Path("tls.pem").write_bytes(
                k.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
        self.cert = digest(ssl.PEM_cert_to_DER_cert(Path("leaf.pem").read_text()))
        addr = load("port.json") if Path("port.json").exists() else 0
        self.server = Server(("127.0.0.1", addr), Peer)
        self.url = "https://127.0.0.1:" + str(self.server.server_port)
        save("port.json", self.server.server_port)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_3
        tls.load_cert_chain("leaf.pem", "tls.pem")
        self.server.tls = tls

    def start(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def signed(self, a):
        return encode(a + [self.sk.sign(encode(a)).hex()])

    def answer(self, raw):
        a = check(raw, self.pin, self.key)
        with self.lock:
            self.count += 1
            require(self.count <= 4000, "BUSY")
            h = digest(raw)
            path = self.home / (digest([self.pin, a[2], a[4]]) + ".json")
            if path.exists():
                prior = load(path)
                if prior[7] == h:
                    return encode(prior)
                values = ["CONFLICT"]
            else:
                try:
                    values = ["OK", *self.dispatch(a[2], a[6], a[7:])]
                except ValueError as e:
                    values = [
                        (
                            str(e)
                            if str(e) in {"UNSUPPORTED", "STALE", "BUSY", "CONFLICT"}
                            else "DENIED"
                        )
                    ]
            out = self.signed([V, self.pin, self.key, a[2], *a[4:7], h, *values])
            require(len(out) <= 32768)
            if not path.exists():
                save(path, json.loads(out))
            return out

    def call(self, peer, method, *args):
        key, url, cert = peer
        word(key)
        word(cert)
        q = [
            V,
            self.pin,
            self.key,
            key,
            secrets.token_hex(16),
            str(int(time.time()) + 45),
            method,
            *args,
        ]
        raw = self.signed(q)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.check_hostname = False
        # Private pinned leaf instead of public PKI. Compare before sending anything.
        ctx.verify_mode = ssl.CERT_NONE
        c = http.client.HTTPSConnection("127.0.0.1", port(url), context=ctx, timeout=36)
        try:
            c.connect()
            require(digest(c.sock.getpeercert(binary_form=True)) == cert)
            c.request("POST", "/alink", raw, {"Content-Type": "application/json"})
            response = c.getresponse()
            require(response.status == 200)
            body = response.read(32769)
        finally:
            c.close()
        a = check(body, self.pin, self.key)
        require(a[2] == key and a[4:7] == q[4:7] and a[7] == digest(raw))
        if method == "quote":
            save("e-" + q[4] + ".json", [json.loads(raw), json.loads(body)])
        require(a[8] == "OK", a[8])
        return a[9:]
