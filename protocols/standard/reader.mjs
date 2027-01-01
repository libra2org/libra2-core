import { market } from "./market-reader.mjs";
// Independent terms and native-byte interpreter. Input is a local typed proof projection.
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import assert from "node:assert/strict";
const integer = (n) => {
  assert(Number.isSafeInteger(n) && n >= 0);
  return n;
};
const word = (s) => {
  assert(/^[a-f0-9]{64}$/.test(s) && !/^0+$/.test(s));
  return Buffer.from(s, "hex");
};
function u64(n) {
  const b = Buffer.alloc(8);
  b.writeBigUInt64LE(BigInt(integer(n)));
  return b;
}
function vector(b) {
  assert(b.length < 128);
  return Buffer.concat([Buffer.from([b.length]), b]);
}
function unique(rows, key, id) {
  const found = rows.filter((x) => x[key] === id);
  assert.equal(found.length, 1);
  return found[0];
}
function preview(m, t) {
  const { profile, pin, publisher, root, seller, worker, price, fee, a, b, preferred, lot, id, expiry, time } = t;
  assert.equal(Object.keys(t).length, 17);
  assert.equal(profile, "ALink/23-candidate");
  assert.equal(pin, m.pin);
  [pin, publisher, root, seller, worker, preferred, id].forEach(word);
  [t.version, t.sequence, time, expiry, price, fee, a, b, lot].forEach(integer);
  const owner = unique(m.people, "id", root),
    shop = unique(m.people, "id", seller);
  const workerGrant = unique(m.grants, "agent", worker),
    offer = unique(m.bids, "keeper", preferred);
  assert(owner.role === 1 && shop.role === 2 && [owner, shop].every((x) => x.joined && !x.recovering && !x.retired));
  assert(
    workerGrant.accepted &&
      !workerGrant.revoked &&
      workerGrant.root === root &&
      workerGrant.supplier === seller &&
      workerGrant.generation === owner.generation,
  );
  assert(price === shop.ask && price >= 120000 && price <= 450000 && offer.price === fee && fee > 0 && fee <= 200000);
  assert(
    expiry > time && expiry - time <= 180 && [shop.expiry, workerGrant.until, offer.until].every((x) => x >= expiry),
  );
  assert(lot <= 5 && a >= 10 && b >= 10 && a + b <= 92);
  assert.equal(
    createHash("sha256")
      .update("industry/v1")
      .update(word(pin))
      .update(word(worker))
      .update(Buffer.alloc(32))
      .update(word(seller))
      .update(u64(lot))
      .digest("hex"),
    id,
  );
  let live = 0;
  for (const j of m.jobs) {
    assert(j.id !== id);
    if (j.owner === root && j.lot === lot && j.stage === 1) assert(j.state === 5 && j.review === 0);
    if (j.supplier === seller && j.state < 4) live++;
  }
  const lock = price + fee,
    bond = Math.trunc(price / 8);
  const groupLeft = m.people.reduce((acc, p) => acc - integer(p.gross), 3000000 - lock);
  const rootLeft = 1000000 - owner.gross - lock,
    workerLeft = workerGrant.limit - workerGrant.used - lock;
  assert(
    m.jobs.length < 96 &&
      live < 3 &&
      owner.open < 2 &&
      owner.credit >= lock &&
      Math.min(groupLeft, rootLeft, workerLeft) >= 0,
  );
  assert(m.reserve - bond >= 3200000 && m.protected === 240000);
  const args = [pin, id, seller, price, a, b, preferred, fee * 6 + lot];
  const e = {
    terms: t,
    entry: publisher + "::lot::backed",
    chain: 4,
    lock,
    gasMax: 1000000,
    rootLeft,
    groupLeft,
    workerLeft,
    generation: owner.generation,
    payout: [price - 40000, 30000, 10000],
    offices: [m.registrar, m.steward],
    bond,
    deliverySeconds: 40,
    reviewSeconds: 18,
    prioritySeconds: 12,
    args,
  };
  const raw = Buffer.concat([
    word(worker),
    u64(t.sequence),
    Buffer.from([2]),
    word(publisher),
    vector(Buffer.from("lot")),
    vector(Buffer.from("backed")),
    Buffer.from([0, 8]),
    ...args.map((x) => vector(typeof x === "string" ? vector(word(x)) : u64(x))),
    u64(10000),
    u64(100),
    u64(expiry),
    Buffer.from([4]),
  ]);
  return [e, raw.toString("hex")];
}
function recover(e, m) {
  const t = e.terms;
  assert.equal(t.pin, m.pin);
  const i = m.jobs.findIndex((z) => z.id === t.id);
  if (i < 0) return "unknown";
  const j = unique(m.jobs, "id", t.id),
    c = m.covers[i];
  assert(j.stage === 1 && j.parent === "0".repeat(64) && j.owner === t.root && j.supplier === t.seller);
  for (const k of ["root", "worker", "price", "a", "b", "lot"]) assert.equal(t[k], j[k]);
  assert(j.generation === e.generation && c.preferred === t.preferred && c.ceiling === t.fee);
  assert([1, 2, 3, 4, 5].includes(j.state));
  return ["", "retained", "verify-delivery", "resolve", "paid", "refunded"][j.state];
}
const input = readFileSync(0, "utf8");
assert(input.length <= 262144);
const x = JSON.parse(input);
const action = { preview, recover, market }[process.argv[2]];
console.log(JSON.stringify(action(...x)));
