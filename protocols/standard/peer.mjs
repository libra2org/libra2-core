// Independent bilateral participant. Prices remain integers through the entire wire path.
import { generateKeyPairSync, sign, verify, createPublicKey, createHash } from "node:crypto";
import { openSync, writeSync, fsyncSync, closeSync } from "node:fs";
import { createInterface } from "node:readline";
import assert from "node:assert/strict";
const sha = (s) => createHash("sha256").update(s, "ascii").digest("hex");
const pack = (a) => {
  assert(Array.isArray(a) && a.every((x) => typeof x === "string" && /^[a-zA-Z0-9./-]{0,512}$/.test(x)));
  return JSON.stringify(a);
};
const decimal = (x) => {
  assert(typeof x === "string" && /^(0|[1-9][0-9]{0,19})$/.test(x) && BigInt(x) < 2n ** 64n);
  return BigInt(x);
};
function solve(service, spec) {
  if (service === "rail/1") {
    const parts = spec.split(".").map(decimal);
    assert(parts.length === 2 && parts.every((x) => x >= 10n) && parts[0] + parts[1] <= 92n);
    return "01".repeat(Number(parts[0])) + "02".repeat(Number(parts[1]));
  }
  assert.equal(service, "schedule/1");
  const jobs = spec.split("-").map((x) => x.split(".").map(decimal));
  assert(jobs.length === 5);
  jobs.forEach(([d, t, w, p, ...rest], i) =>
    assert(!rest.length && d > 0n && d <= 9n && t > 0n && t <= 45n && w > 0n && w <= 99n && p <= BigInt(i)),
  );
  function search(s, time) {
    if (s.length === 5) return [0n, s];
    let best = [-1n, ""];
    for (const [i, [duration, deadline, benefit, parent]] of jobs.entries()) {
      if (s.includes(String(i + 1)) || (parent && !s.includes(String(parent)))) continue;
      const end = time + duration;
      const [remaining, seq] = search(s + String(i + 1), end);
      const value = remaining + (end <= deadline ? benefit : 0n);
      if (value > best[0]) best = [value, seq];
    }
    return best;
  }
  return search("", 0n)[1];
}
async function run() {
  const { publicKey, privateKey } = generateKeyPairSync("ed25519");
  const own = publicKey.export({ type: "spki", format: "der" }).subarray(-32).toString("hex");
  const rl = createInterface({ input: process.stdin, crlfDelay: Infinity });
  const iter = rl[Symbol.asyncIterator]();
  const read = async () => {
    const r = await iter.next();
    assert(!r.done && r.value.length <= 4096);
    return r.value;
  };
  console.log(own);
  let config = JSON.parse(await read());
  if (config.discover) {
    const x = config.discover;
    assert(
      x.length === 6 &&
        x[0] === "ALink/23-candidate" &&
        x[1] === "discover/1" &&
        ["rail/1", "schedule/1"].includes(x[5]),
    );
    assert(x.slice(2, 5).every((s) => /^[a-f0-9]{64}$/.test(s)));
    const c = config.cost;
    const body = [...x, own, String((BigInt(c) * 11n + 9n) / 10n), String(config.until), "claim-only"];
    console.log(pack([...body, sign(null, Buffer.from(pack(body)), privateKey).toString("hex")]));
    config = JSON.parse(await read());
    assert(config.cost === c && config.role === "seller" && config.base[8] === body[8]);
    assert.deepEqual(config.base.slice(2, 7), [x[2], x[3], own, x[4], x[5]]);
  }
  const { base, role, cost, outside, limit, now, until } = config;
  for (const n of [now, until, limit, role === "buyer" ? outside : cost]) assert(Number.isSafeInteger(n) && n >= 0);
  assert(limit <= 1000000 && (role === "buyer" ? outside : cost) <= 1000000);
  assert.equal(base.length, 9);
  assert.equal(base[0], "ALink/23-candidate");
  assert.equal(base[1], "bilateral/1");
  for (const s of base.slice(2, 6)) assert(typeof s === "string" && /^[0-9a-f]{64}$/.test(s) && s !== "0".repeat(64));
  const buyer = role === "buyer";
  assert((buyer || role === "seller") && base[buyer ? 3 : 4] === own && base[3] !== base[4]);
  assert(decimal(base[8]) > BigInt(now) && decimal(base[8]) <= BigInt(until));
  const other = createPublicKey({
    key: Buffer.from("302a300506032b6570032100" + base[buyer ? 4 : 3], "hex"),
    format: "der",
    type: "spki",
  });
  const output = solve(base[6], base[7]);
  let price = "0",
    parent = "0".repeat(64);
  const fd = openSync("journal", "ax", 0o600);
  for (const [i, verb] of ["need", "quote", "reserve", "deliver", "accept"].entries()) {
    const mine = buyer === (i % 2 === 0);
    let line = mine ? "" : await read();
    if (i === 1) {
      price = mine ? String((BigInt(cost) * 11n + 9n) / 10n) : JSON.parse(line)[10];
      assert(decimal(price) > 0n && decimal(price) <= 1000000n);
    }
    if (i === 2 && buyer) assert(decimal(price) <= BigInt(limit) && decimal(price) <= BigInt(outside));
    const data = [...base, verb, price, parent, i === 3 ? output : i === 4 ? sha(output) : ""];
    const payload = Buffer.from(pack(data));
    if (mine) line = pack([...data, sign(null, payload, privateKey).toString("hex")]);
    else {
      const rec = JSON.parse(line);
      const sig = rec.pop();
      assert(/^[a-f0-9]{128}$/.test(sig) && line === pack([...data, sig]));
      assert(verify(null, payload, other, Buffer.from(sig, "hex")));
    }
    writeSync(fd, line + "\n");
    fsyncSync(fd);
    if (mine) console.log(line);
    parent = sha(line);
  }
  closeSync(fd);
  rl.close();
}
run()
  .then(() => process.exit(0))
  .catch(() => process.exit(3));
