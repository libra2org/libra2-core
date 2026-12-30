// ALink 1.0.0-rc.1 private transport. No signing RPC, dynamic endpoints or version fallback.
import https from "node:https";
import { createHash, createPrivateKey, createPublicKey, sign, verify, randomUUID, X509Certificate } from "node:crypto";
import { readFileSync as read, writeFileSync, existsSync, renameSync, appendFileSync } from "node:fs";
import assert from "node:assert/strict";
export const get = (p) => JSON.parse(read(p));
export const put = (p, x) => {
  writeFileSync(p + ".tmp", JSON.stringify(x), { mode: 0o600, flush: true });
  renameSync(p + ".tmp", p);
};
export const c = get("operator.json"),
  me = c.name,
  id = c.roles.indexOf(me);
export const hash = (x) =>
  createHash("sha256")
    .update(Buffer.isBuffer(x) ? x : JSON.stringify(x))
    .digest("hex");
export const log = (type, data) =>
  appendFileSync("export/trace.ndjson", JSON.stringify({ type, ms: Date.now(), data }) + "\n");
const tls = {
  key: read("tls.pem"),
  cert: read("certificate.pem"),
  ca: new X509Certificate(read("ca.der")).toString(),
  minVersion: "TLSv1.3",
  rejectUnauthorized: true,
};
const sk = createPrivateKey({
  key: Buffer.concat([Buffer.from("302e020100300506032b657004220420", "hex"), read("signer")]),
  type: "pkcs8",
  format: "der",
});
const version = "1.0.0-rc.1";
const signBody = (b) => ({ b, s: sign(null, Buffer.from(JSON.stringify(b)), sk).toString("hex") });
function check(x, peer, cert) {
  const { b, s } = x,
    p = c.peers[peer];
  assert(
    p &&
      p.cert === cert &&
      b.from === peer &&
      b.to === me &&
      b.pin === c.pin &&
      b.version === version &&
      b.mandate === 1 &&
      b.generation === (p.generation ?? 1),
  );
  assert(Number.isSafeInteger(b.exp) && Date.now() <= b.exp && b.exp <= Date.now() + 60000);
  assert(/^[a-f0-9-]{36}$/.test(b.id) && typeof b.method === "string");
  const pk = createPublicKey({
    key: Buffer.from("302a300506032b6570032100" + p.key, "hex"),
    format: "der",
    type: "spki",
  });
  assert(verify(null, Buffer.from(JSON.stringify(b)), pk, Buffer.from(s, "hex")));
  return b;
}
async function body(r) {
  let n = 0,
    chunks = [];
  for await (const a of r) {
    n += a.length;
    assert(n <= 32768);
    chunks.push(a);
  }
  return JSON.parse(Buffer.concat(chunks));
}
const endpoint = (p) => {
  assert(p.host === "127.0.0.1" || (c.profile === "private" && c.authorizedHosts.includes(p.host)));
  assert(/^(127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)$/.test(p.host));
  return { host: p.host, port: p.port };
};
export function serve(dispatch) {
  let count = 0;
  const srv = https.createServer(
    { ...tls, requestCert: true, requestTimeout: 5000, headersTimeout: 4500 },
    async (req, res) => {
      try {
        assert(req.method === "POST" && req.url === "/alink" && ++count <= 2000);
        const cert = hash(req.socket.getPeerCertificate().raw),
          x = await body(req),
          q = check(x, x.b.from, cert);
        const path = "in-" + q.id + ".json";
        let out;
        if (existsSync(path)) {
          const old = get(path);
          assert(old.digest === hash(x));
          out = old.out;
        } else {
          const result = dispatch(q);
          out = signBody({
            ...q,
            generation: c.peers[me].generation ?? 1,
            from: me,
            to: q.from,
            request: hash(x),
            data: result,
          });
          put(path, { digest: hash(x), out });
          log("served", { x, out });
        }
        res.end(JSON.stringify(out));
      } catch (e) {
        log("denied", String(e).slice(0, 120));
        res.writeHead(403);
        res.end();
      }
    },
  );
  srv.maxConnections = 24;
  srv.listen(endpoint(c.peers[me]));
  return srv;
}
export async function ask(to, method, data) {
  const x = signBody({
    version,
    mandate: 1,
    generation: c.peers[me].generation ?? 1,
    from: me,
    to,
    pin: c.pin,
    id: randomUUID(),
    exp: Date.now() + 45000,
    method,
    data,
  });
  const path = "out-" + x.b.id + ".json";
  put(path, { x });
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const out = await new Promise((resolve, reject) => {
        const r = https.request(
          {
            ...tls,
            ...endpoint(c.peers[to]),
            servername: "localhost",
            method: "POST",
            path: "/alink",
            agent: false,
            signal: AbortSignal.timeout(2400),
          },
          async (res) => {
            try {
              assert(res.statusCode === 200);
              const cert = hash(res.socket.getPeerCertificate().raw);
              const y = await body(res),
                b = check(y, to, cert);
              assert(b.id === x.b.id && b.request === hash(x) && b.method === method);
              resolve(y);
            } catch (e) {
              reject(e);
            }
          },
        );
        r.on("error", reject);
        r.end(JSON.stringify(x));
      });
      put(path, { x, out });
      log("answered", { x, out, bytes: JSON.stringify({ x, out }).length });
      return out;
    } catch (e) {
      if (attempt) log("missing", { to, method, error: String(e).slice(0, 120) });
    }
  }
  return null;
}
