// Replacement client, JavaScript path. Empty directory, trust anchor, principal, scope, signer interface.
// No order identifier on input. One authenticated boundary; both calculators must agree before any signing.
import assert from "node:assert/strict";
import { createHash, createPublicKey, verify } from "node:crypto";
import { readFileSync, writeFileSync, mkdirSync, appendFileSync, existsSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { market as decodeMarket } from "../standard/market-reader.mjs";
import * as safe from "./safe.mjs";

const c = JSON.parse(readFileSync("trust.json", "utf8"));
const word = /^[a-f0-9]{64}$/;
const ZERO = "0".repeat(64);
const pub = c.addresses.publisher;
assert([c.pin, c.principal, pub].every((x) => word.test(x)));
assert(/^http:\/\/127\.0\.0\.1:[1-9][0-9]{3,4}\/v1$/.test(c.url));
const here = new URL(".", import.meta.url).pathname;
const canon = (v) => Array.isArray(v) ? v.map(canon) : v && typeof v === "object" ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, canon(v[k])])) : v;
const wire = (v) => JSON.stringify(canon(v));
const save = (name, v) => writeFileSync(name, JSON.stringify(v, null, 1), { flag: "wx" });
const tick = (event, data = {}) => appendFileSync("clock.ndjson", wire({ event, ns: Number(BigInt(Date.now()) * 1000000n), ...data }) + "\n");

async function get(path) {
  const res = await fetch(c.url + path, { redirect: "error", signal: AbortSignal.timeout(5000) });
  assert(res.ok, "endpoint " + res.status);
  const text = await res.text();
  assert(text.length <= 2097152);
  return JSON.parse(text);
}

function proof(h) {
  assert(word.test(h));
  const out = process.cwd() + "/proofs/" + h + ".bcs";
  const tx = JSON.parse(execFileSync(process.env.BIN + "/agent-wallet", [existsSync(out) ? "stranger-replay" : "stranger-proof", process.cwd(), c.pin, c.waypoint, "0x" + h, out], { timeout: 80000, maxBuffer: 1 << 22 }));
  assert(tx.tx_hash === "0x" + h && tx.native_pin === c.pin && tx.waypoint === c.waypoint && tx.success);
  assert.equal(tx.module, pub + "::lot");
  const m = decodeMarket(tx.market);
  assert.equal(m.pin, c.pin);
  return { v: tx, m };
}

function both(op, m, root, time, policy, proposal = null, charter = "exit") {
  const q = { op, market: m, root, time, policy, charter };
  if (proposal) q.proposal = proposal;
  let mine;
  try {
    mine = op === "decide" ? safe.decide(m, root, proposal, time, charter, policy)
      : op === "actions" ? safe.actions(m, root, time, charter, policy)
      : op === "possible" ? safe.possible(m, root, time, charter, policy) : safe.proved(m, root);
  } catch (e) { if (!(e instanceof safe.Refusal)) throw e; mine = { allow: false, quarantine: true, reason: e.message }; }
  const a = wire(mine);
  const b = execFileSync(process.env.ALINK_PY, ["-I", here + "safe.py"], { input: wire(q), timeout: 30000, maxBuffer: 1 << 22 }).toString().trim();
  assert.equal(a, b, "the two readers disagree");
  return mine;
}

function verifyPolicy() {
  const pol = c.policy;
  if (!pol) return null;
  const pk = Buffer.from(pol.publicKey, "hex");
  assert.equal(createHash("sha3-256").update(Buffer.concat([pk, Buffer.from([0])])).digest("hex"), c.principal, "policy signer");
  const key = createPublicKey({ key: Buffer.concat([Buffer.from("302a300506032b6570032100", "hex"), pk]), format: "der", type: "spki" });
  const data = Buffer.concat([Buffer.from("ALink/24-policy\0"), Buffer.from(wire(pol.policy))]);
  assert(verify(null, data, key, Buffer.from(pol.signature, "hex")), "policy signature");
  assert(pol.policy.principal === c.principal && pol.policy.pin === c.pin);
  return pol.policy;
}

function oneUnit(m, root, now, policy, base) {
  // Matched one-unit-over pair on the live boundary: only the quoted price and ceiling change.
  const hidden = new Set(Object.keys(both("possible", m, root, now, policy).suppliersHidden || {}));
  const free = m.people.filter((q) => q.role === 2 && q.joined && !q.retired && q.expiry > now && !hidden.has(q.id)).map((q) => q.id);
  if (!free.length) return { reachable: false, reason: "every live supplier is bound to a live grant; its ask also bounds the hidden order" };
  base = { ...base, supplier: free[0] };
  const bounds = both("decide", m, root, now, policy, base).bounds;
  const target = bounds.rootRemaining + 1;
  if (target > 450000 + 200000 || target < 120000) return { reachable: false, target, reason: "outside the charter's price and ceiling ranges" };
  const keeper = "11".repeat(32);
  const out = { reachable: true, target, keeper, supplier: free[0] };
  for (const [name, total] of [["over", target], ["under", target - 1]]) {
    const price = Math.min(450000, total), ceiling = total - price;
    const mm = JSON.parse(JSON.stringify(m));
    for (const q of mm.people) if (q.id === base.supplier) q.ask = price;
    mm.bids = mm.bids.filter((b) => b.keeper !== keeper).concat([{ keeper, price: ceiling, until: now + 3600, earned: 0, drawn: 0 }]);
    const prop = { ...base, price, ceiling, preferred: ceiling ? keeper : ZERO };
    out[name] = { ...both("decide", mm, root, now, policy, prop), proposal: prop, counterfactual: "supplier ask and keeper quote only" };
  }
  return out;
}

async function discover() {
  const head = await get("");
  let end = Number(head.ledger_version) + 1;
  for (let n = 0; n < 60; n++) {
    const start = Math.max(0, end - 16);
    const page = await get("/transactions?start=" + start + "&limit=" + (end - start));
    for (const row of page.reverse()) {
      if (row.type !== "user_transaction" || !row.success || !(row.payload?.function || "").includes("::lot::")) continue;
      const h = row.hash.slice(2);
      const { v, m } = proof(h);
      // The Market changes only through charter transactions: the latest one is the exact current state.
      assert(v.version >= c.minimum && v.ledger_version >= c.introduced, "boundary older than the introduction");
      return { locator: h, version: v.version, ledgerVersion: v.ledger_version, time: v.ledger_time, market: m };
    }
    if (!start) break;
    end = start;
  }
  throw new Error("no authenticated boundary");
}

async function authority(req) {
  const res = await fetch("http://" + c.authority + "/", { method: "POST", body: JSON.stringify(req), headers: { "Content-Type": "application/json" }, signal: AbortSignal.timeout(120000) });
  const out = await res.json();
  tick("authority", { op: req.op, ok: out.ok, reason: out.reason });
  return out;
}

const normalize = (d) => Object.fromEntries(Object.entries(d).map(([k, v]) => [k, typeof v === "string" ? (v.startsWith("0x") ? v.slice(2).padStart(64, "0") : Number(v)) : Array.isArray(v) ? v.map(normalize) : v && typeof v === "object" ? Number(v.value) : v]));

async function marketNow() {
  const m = normalize((await get("/accounts/0x" + pub + "/resource/0x" + pub + "::lot::Market")).data);
  assert.equal(m.pin, c.pin);
  return m;
}

async function waitState(job, states, ms = 90000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const m = await marketNow();
    const j = m.jobs.find((x) => x.id === job);
    if (j && states.includes(j.state)) return j;
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error("job state");
}

const serial = (pin, worker, lot, parent, seller) => {
  const le = Buffer.alloc(8); le.writeBigUInt64LE(BigInt(lot));
  return createHash("sha256").update(Buffer.concat([Buffer.from("industry/v1"), ...[pin, worker, parent, seller].map((h) => Buffer.from(h, "hex")), le])).digest("hex");
};

async function reconcile(policy, root) {
  const d = await discover();
  const facts = both("proved", d.market, root, d.time, policy);
  const could = both("possible", d.market, root, d.time, policy);
  const ledger = { version: d.version, time: d.time, rows: facts.rows, gross: facts.gross, credit: facts.credit, fees: facts.rows.filter((r) => r.state === 4).length * 40000, lotsHeld: facts.lotsHeld, hidden: could.grants, unknown: could.grants.filter((g) => g.state === "live") };
  save("obligations.json", ledger);
  tick("reconciled", { open: facts.rows.filter((r) => r.state < 4).length, unknown: ledger.unknown.length });
  return ledger;
}

async function replace() {
  tick("start");
  const policy = verifyPolicy();
  const root = c.principal;
  const d = await discover();
  const m = d.market, now = d.time;
  tick("boundary", { version: d.version, ledgerTime: now, locator: d.locator });
  const facts = both("proved", m, root, now, policy), could = both("possible", m, root, now, policy), acts = both("actions", m, root, now, policy);
  save("scope.json", { boundary: { version: d.version, time: now, locator: d.locator }, proved: facts, possible: could, actions: acts.actions });
  const need = c.need;
  const suppliers = m.people.filter((p) => p.role === 2 && p.joined && !p.retired && p.expiry > now).map((p) => [p.ask, p.id]).sort((a, b) => a[0] - b[0]);
  const decisions = { positive: [] };
  let chosen = null;
  for (const [ask, sid] of suppliers) {
    const prop = { price: ask, ceiling: 0, lot: need.lot, supplier: sid, preferred: ZERO };
    const dec = both("decide", m, root, now, policy, prop);
    decisions.positive.push({ proposal: prop, decision: dec });
    if (dec.allow && !chosen) chosen = prop;
  }
  const unbounded = JSON.parse(JSON.stringify(policy));
  for (const w of Object.values(unbounded.workers)) w.maxExposure = 1000000;
  const base = chosen || { price: suppliers[0][0], ceiling: 0, lot: need.lot, supplier: suppliers[0][1], preferred: ZERO };
  decisions["negative-exposure"] = both("decide", m, root, now, unbounded, base);
  decisions["negative-lot"] = both("decide", m, root, now, policy, { ...base, lot: could.lotsHidden.length ? could.lotsHidden[0] : 0 });
  decisions["one-unit"] = oneUnit(m, root, now, policy, base);
  const everything = JSON.parse(JSON.stringify(policy));
  for (const w of Object.values(everything.workers)) w.lots = [0, 1, 2, 3, 4, 5];
  decisions.wait = both("decide", m, root, now, everything, base);
  tick("decided", { positive: !!chosen, negativeExposure: decisions["negative-exposure"].allow, negativeLot: decisions["negative-lot"].allow, wait: decisions.wait.allow });
  const ou = decisions["one-unit"];
  // The wait world is a wait world only while an order can still be hidden; once A is proved
  // (posted arm) nothing overlaps and the cautious wait must not be imposed.
  const hiddenPossible = could.lotsHidden.length > 0 || could.openHidden > 0;
  decisions.hiddenPossible = hiddenPossible;
  save("decisions.json", decisions);
  assert(!decisions["negative-lot"].allow, "a negative control was allowed");
  assert(decisions.wait.allow === !hiddenPossible, "wait world verdict contradicts the hidden bound");
  assert(ou.reachable === false || (ou.over.allow === false && ou.under.allow === true), "the one-unit pair did not split");
  if (!chosen) {
    save("purchase.json", { outcome: "declined", reason: "no supplier affordable in every history", need });
    tick("declined");
    return reconcile(policy, root);
  }
  const g = await authority({ op: "grant", supplier: chosen.supplier, limit: chosen.price, until: now + 600 });
  assert(g.ok, g.reason);
  const job = serial(c.pin, g.worker, chosen.lot, ZERO, chosen.supplier);
  tick("authorized", { job, exposure: chosen.price, versions: { evidence: d.version } });
  const b = await authority({ op: "backed", id: job, seller: chosen.supplier, price: chosen.price, a: need.a, b: need.b, preferred: ZERO, fee: 0, lot: chosen.lot });
  assert(b.ok && b.success, b.reason);
  tick("booked", { hash: b.hash });
  const j = await waitState(job, [2, 5]);
  assert.equal(j.state, 2, "B was not delivered");
  const cons = await authority({ op: "consume", id: job });
  assert(cons.ok && cons.success, cons.reason);
  const { v, m: m2 } = proof(cons.hash);
  const jj = m2.jobs.find((x) => x.id === job);
  assert(jj && jj.state === 4 && v.function === "consume", "consume not certified");
  tick("used", { hash: cons.hash, version: v.version, ledgerTime: v.ledger_time });
  save("purchase.json", { outcome: "used", job, proposal: chosen, booked: b.hash, consumed: cons.hash, usedVersion: v.version, usedTime: v.ledger_time, otherRowsAtUse: m2.jobs.filter((x) => x.root === root && x.id !== job).length, gas: v.gas });
  const rev = await authority({ op: "suspend", worker: c.policy.policy.original });
  assert(rev.ok && rev.success, rev.reason);
  const d2 = await discover();
  // After the lawful revocation the lot A may have taken is decided again: allowed when A never
  // booked (held arm), refused for a proved row when A did book (posted arm). Never for a hidden reason.
  const lotA = could.lotsHidden.length ? could.lotsHidden[0] : 0;
  const after = both("decide", d2.market, root, d2.time, everything, { ...base, lot: lotA });
  const same = both("decide", d2.market, root, d2.time, everything, base);
  save("wait.json", { before: decisions.wait, revoked: rev.hash, afterVersion: d2.version, lotA, after, sameLot: same });
  assert(after.allow || String(after.missingFact).includes("proved row"), "a hidden reason survived the revocation");
  tick("revoked", { hash: rev.hash, allowAfter: after.allow });
  return reconcile(policy, root);
}

async function inspect() {
  tick("start");
  const policy = verifyPolicy();
  const root = c.principal;
  const d = await discover();
  const facts = both("proved", d.market, root, d.time, policy), could = both("possible", d.market, root, d.time, policy), acts = both("actions", d.market, root, d.time, policy);
  save("scope.json", { boundary: { version: d.version, ledgerVersion: d.ledgerVersion, time: d.time, locator: d.locator }, proved: facts, possible: could, actions: acts.actions });
  tick("boundary", { version: d.version, ledgerTime: d.time, rows: facts.rows.length, open: facts.rows.filter((r) => r.state < 4).length });
  return reconcile(policy, root);
}

mkdirSync("proofs", { recursive: true });
assert(["replace", "inspect"].includes(process.argv[2]));
await (process.argv[2] === "replace" ? replace() : inspect());
