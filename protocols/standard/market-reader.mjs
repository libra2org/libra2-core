// A bounded BCS reader for a verified lot::Market resource.
// Native values outside this profile's safe integer domain are refused.
import assert from "node:assert/strict";
export function market(hex) {
  assert(typeof hex === "string" && hex.length <= 131072 && hex.length % 2 === 0 && /^[0-9a-f]+$/.test(hex));
  const bytes = Buffer.from(hex, "hex");
  let offset = 0;
  function octet() {
    assert(offset < bytes.length);
    return bytes[offset++];
  }
  function bool() {
    const x = octet();
    assert(x < 2);
    return x === 1;
  }
  function addr() {
    assert(offset + 32 <= bytes.length);
    offset += 32;
    return bytes.toString("hex", offset - 32, offset);
  }
  function blob() {
    assert.equal(octet(), 32);
    return addr();
  }
  function amount() {
    const num = bytes.readBigUInt64LE(offset);
    offset += 8;
    assert(num <= BigInt(Number.MAX_SAFE_INTEGER));
    return Number(num);
  }
  function fields(names) {
    return Object.fromEntries(names.split(" ").map((n) => [n, amount()]));
  }
  function rows(max, key, fn) {
    // Every vector in this immutable module has a bound below 128.
    const length = octet();
    assert(length <= max);
    const result = Array.from({ length }, fn);
    if (key) assert.equal(new Set(result.map((x) => x[key])).size, length);
    return result;
  }
  const pin = blob(),
    registrar = addr(),
    steward = addr();
  const people = rows(12, "id", () => ({
    id: addr(),
    controller: addr(),
    successor: addr(),
    approved: bool(),
    joined: bool(),
    recovering: bool(),
    retired: bool(),
    ...fields("generation credit gross open role ask assembly expiry"),
    confirmed: bool(),
  }));
  const grants = rows(72, "agent", () => ({
    agent: addr(),
    root: addr(),
    supplier: addr(),
    ...fields("generation limit used until"),
    revoked: bool(),
    accepted: bool(),
  }));
  const jobs = rows(96, "id", () => ({
    id: blob(),
    root: addr(),
    worker: addr(),
    supplier: addr(),
    ...fields("generation price a b expires review result state"),
    parent: blob(),
    ...fields("stage lot"),
    owner: addr(),
    right: amount(),
  }));
  const funds = fields("vault reserve bonds protected escrow fees");
  const bids = rows(8, "keeper", () => ({ keeper: addr(), ...fields("price until earned drawn") }));
  const covers = rows(96, null, () => ({ preferred: addr(), ceiling: amount(), winner: addr(), closed: amount() }));
  assert.equal(covers.length, jobs.length);
  const contingent = amount();
  assert.equal(offset, bytes.length);
  return { pin, registrar, steward, people, grants, jobs, ...funds, bids, covers, contingent };
}
