// SPDX-License-Identifier: Apache-2.0
// ALink 0.3 quote profile. Node 22, no dependency on the Python or Rust codecs.
import { createServer, connect, type TLSSocket } from "node:tls";
import { X509Certificate, createHash, createPublicKey, createPrivateKey, sign, verify, randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";

const [, , path, port, peer] = process.argv;
const read = (file: string) => readFileSync(path + "/" + file);
const { actor, domain, peers } = JSON.parse(read("config.json").toString());
const version = "0.3.0";
const now = () => Math.floor(Date.now() / 1000);
const hash = (data: Buffer | string) => createHash("sha256").update(data).digest("hex");
function canonical(v: any, d = 0): string {
  assert(d <= 12);
  if (Array.isArray(v)) return "[" + v.map((x) => canonical(x, d + 1)).join(",") + "]";
  if (v && typeof v === "object")
    return (
      "{" +
      Object.keys(v)
        .sort()
        .map((k) => canonical(k, d + 1) + ":" + canonical(v[k], d + 1))
        .join(",") +
      "}"
    );
  assert(typeof v === "string" ? /^[ -~]*$/.test(v) : Number.isSafeInteger(v) && v >= 0);
  return JSON.stringify(v);
}
const key = createPrivateKey({
  key: Buffer.concat([Buffer.from("302e020100300506032b657004220420", "hex"), read("signer")]),
  type: "pkcs8",
  format: "der",
});
function packet(body: any) {
  return { body, signature: sign(null, Buffer.from(canonical(body)), key).toString("hex") };
}
const opts = {
  cert: read("certificate.pem"),
  key: read("tls.pem"),
  ca: new X509Certificate(read("ca.der")).toString(),
  minVersion: "TLSv1.3" as const,
  rejectUnauthorized: true,
};
async function receive(s: TLSSocket) {
  s.setTimeout(3500, () => s.destroy());
  let raw = Buffer.alloc(0);
  for await (const chunk of s.iterator({ destroyOnReturn: false })) {
    assert(raw.length + chunk.length <= 65536);
    raw = Buffer.concat([raw, chunk]);
    if (!raw.includes(10)) continue;
    const msg = JSON.parse(raw.toString());
    assert(raw.equals(Buffer.from(canonical(msg) + "\n")));
    const { body: b, signature } = msg;
    assert(Object.keys(msg).length === 2 && typeof signature === "string" && /^[a-f0-9]{128}$/.test(signature));
    assert(typeof b.actor === "string" && Object.hasOwn(peers, b.actor));
    const p = peers[b.actor];
    assert(s.authorized && p.cert === hash(s.getPeerCertificate().raw));
    const pk = createPublicKey({
      key: Buffer.from("302a300506032b6570032100" + p.key, "hex"),
      type: "spki",
      format: "der",
    });
    assert(verify(null, Buffer.from(canonical(b)), pk, Buffer.from(signature, "hex")));
    assert(
      b.domain === domain &&
        b.version === version &&
        Number.isSafeInteger(b.expires) &&
        b.expires > now() &&
        b.expires <= now() + 60,
    );
    return msg;
  }
  throw Error("incomplete");
}
function answer(method: string, params: any, target: string) {
  if (method === "link.negotiate" && canonical(params) === "{}") return { version };
  assert(method === "service.quote" && canonical(params) === '{"service":"layout"}');
  return { price: peers[target].price, service: "layout" };
}
if (port) {
  for (const method of ["link.negotiate", "service.quote"]) {
    const params = method === "link.negotiate" ? {} : { service: "layout" };
    const req = packet({
      actor,
      domain,
      version,
      to: peer,
      id: randomBytes(16).toString("hex"),
      expires: now() + 60,
      method,
      params,
    });
    const s = connect({ ...opts, host: "127.0.0.1", servername: "localhost", port: Number(port) }, () => {
      assert(hash(s.getPeerCertificate().raw) === peers[peer].cert);
      s.write(canonical(req) + "\n");
    });
    try {
      const { body: b } = await receive(s);
      assert(
        Object.keys(b).length === 6 &&
          b.actor === peer &&
          b.expires === req.body.expires &&
          b.request === hash(canonical(req)),
      );
      assert.deepEqual(b.result, answer(method, params, peer));
      console.log(canonical(b.result));
    } finally {
      s.destroy();
    }
  }
} else {
  const seen = new Map<string, number>();
  const server = createServer({ ...opts, requestCert: true, handshakeTimeout: 3500 }, async (s) => {
    s.on("error", () => s.destroy());
    try {
      const msg = await receive(s);
      const b = msg.body;
      assert(Object.keys(b).length === 8 && b.to === actor && typeof b.id === "string" && /^[a-f0-9]{32}$/.test(b.id));
      const result = answer(b.method, b.params, actor);
      for (const [k, v] of seen) if (v <= now()) seen.delete(k);
      const k = canonical([b.actor, b.id]);
      assert(!seen.has(k) && seen.size < 4096);
      seen.set(k, b.expires);
      s.end(
        canonical(packet({ actor, domain, version, expires: b.expires, request: hash(canonical(msg)), result })) + "\n",
      );
    } catch {
      s.destroy();
    }
  });
  server.maxConnections = 16;
  server.listen(0, "127.0.0.1", () => {
    const a = server.address();
    if (a && typeof a === "object") console.log(a.port);
  });
}
