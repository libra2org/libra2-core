// The returning customer's replacement client, JavaScript path. Same contract as client25.py, written apart from it:
// empty directory, trust.json in, result.json out, the stage read from the ledger and never from a journal.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { request } from "node:http";
import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { market as decode } from "../standard/market-reader.mjs";
import { answer, LIMIT, SPONSOR } from "./calc.mjs";

const c = JSON.parse(readFileSync("trust.json", "utf8")), here = new URL(".", import.meta.url).pathname, cwd = process.cwd();
const pub = c.addresses.publisher, root = c.principal, need = c.need, ZERO = "0".repeat(64);
assert([c.pin, pub, root].every((x) => /^[a-f0-9]{64}$/.test(x)) && /^http:\/\/127\.0\.0\.1:\d{4,5}\/v1$/.test(c.url));
const canon = (v) => Array.isArray(v) ? v.map(canon) : v && typeof v === "object" ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, canon(v[k])])) : v;
const save = (n, v) => writeFileSync(n, JSON.stringify(canon(v), null, 1));
const tick = (event, data = {}) => appendFileSync("clock.ndjson", JSON.stringify(canon({ event, ms: Date.now(), ...data })) + "\n");
const wallet = (...a) => JSON.parse(execFileSync(process.env.BIN + "/agent-wallet", a, { timeout: 300000, maxBuffer: 1 << 23 }));
const active = (p) => p.joined && !p.retired && !p.recovering;
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
let gas = 0;

async function get(path = "") {
  const r = await fetch(c.url + path, { redirect: "error", signal: AbortSignal.timeout(8000) }); assert(r.ok, "endpoint " + r.status); return r.json();
}

function both(op, m, now, proposal) {
  const q = { op, market: m, root, time: now, charter: "return", ...(proposal ? { proposal } : {}) }, mine = answer(q);
  assert.equal(execFileSync(process.env.ALINK_PY, ["-I", here + "calc.py"], { input: JSON.stringify(q), timeout: 30000, maxBuffer: 1 << 22 }).toString().trim(), mine, "the two calculators disagree");
  return JSON.parse(mine);
}

function prove(h) {
  const f = cwd + "/proofs/" + h + ".bcs", v = wallet(existsSync(f) ? "stranger-replay" : "stranger-proof", cwd, c.pin, c.waypoint, "0x" + h, f);
  assert(v.tx_hash === "0x" + h && v.native_pin === c.pin && v.waypoint === c.waypoint && v.success && v.module === pub + "::lot");
  const m = decode(v.market); assert.equal(m.pin, c.pin); return { v, m };
}

async function locator() {
  for (let end = Number((await get()).ledger_version) + 1; end > 0;) {
    const start = Math.max(0, end - 100), page = await get(`/transactions?start=${start}&limit=${end - start}`);
    const hit = page.reverse().find((x) => x.type === "user_transaction" && x.success && (x.payload?.function || "").includes("::lot::"));
    if (hit) return hit.hash.slice(2).padStart(64, "0");
    end = start;
  }
  throw new Error("no charter transaction");
}

// The same interval may be proved twice while nothing changes, so every proof has its own number.
let proofs = 0;
const interval = (a, b) => wallet("stranger-span", cwd, c.pin, c.waypoint, pub, String(a), String(b), `${cwd}/spans/${a}-${b}-${proofs++}.bcs`);

async function boundary() {
  const t0 = Date.now(), listed = await locator(), omitted = [];
  let h = listed, { v, m } = prove(h), end = v.version, links = 0, head, time;
  assert(v.version >= c.minimum, "older than the introduction");
  for (;;) {
    let s = interval(end, end + 1); const writers = [...s.writers]; links += s.links; end = s.to; head = Math.max(end, s.ledger_version);
    while (end < head) { s = interval(end, Math.min(head, end + 2048)); writers.push(...s.writers); links += s.links; end = s.to; }
    time = s.ledger_time;
    if (!writers.length) break;
    omitted.push(...writers.map((w) => w[0])); h = writers.at(-1)[1].slice(2).padStart(64, "0"); ({ v, m } = prove(h));
  }
  assert(Math.abs(Date.now() / 1000 - time) < 120, "the certified head is stale");
  const out = { listed, locator: h, version: v.version, completeThrough: end, head, time, omitted, links, took: Date.now() - t0 };
  tick("boundary", out); return { ...out, market: m };
}

function ask(op, body = {}) {
  return new Promise((ok, bad) => {
    const [host, port] = c.signer.split(":"), data = JSON.stringify({ op, ...body });
    const q = request({ host, port, method: "POST", path: "/", headers: { "Content-Type": "application/json", "Content-Length": data.length }, timeout: 150000 }, (r) => {
      let s = ""; r.on("data", (x) => (s += x)); r.on("end", () => {
        const out = JSON.parse(s);
        try { assert(out.ok, op + ": " + out.reason); assert(out.success ?? true, op + ": " + out.execution); } catch (e) { return bad(e); }
        tick("answer", { op, already: !!out.already, version: out.version ?? null, gas: out.gas || 0 }); gas += out.gas || 0; ok(out);
      });
    });
    q.on("error", bad);
    // Under a declared fault this client is killed with its request in flight.
    q.end(data, () => { tick("request", { op }); if (c.cut === op) process.kill(process.pid, "SIGKILL"); });
  });
}

const score = (value, price, cost, [misses, seen]) => { const n = 40 + 10 * seen, f = 11 + 10 * misses; return Math.floor(((n - f) * (value - price)) / n) - cost; };

function choose(m, now) {
  const act = both("actions", m, now), me = m.people.find((p) => p.id === root), back = act.actions.find((a) => a.action === "return"), o = need.outside, cost = c.returnCost;
  const options = [{ route: "outside", price: o.price, gas: 0, net: score(need.value, o.price, 0, o.seen) }];
  for (const s of m.people) {
    if (s.role !== 2 || !active(s) || s.expiry <= now + 120) continue;
    const blocked = act.proved.lotsHeld.includes(need.lot) ? "lot consumed" : s.ask > back.remaining ? "lifetime limit" : back.slotsLeft < 1 ? "no worker slot" : act.proved.groupGross + s.ask > SPONSOR ? "common mandate" : null;
    const past = act.proved.rows.filter((r) => r.supplier === s.id);
    options.push({ route: s.id, price: s.ask, gas: cost, blocked, net: score(need.value, s.ask, cost, [past.filter((r) => r.state === 5).length, past.filter((r) => r.state >= 4).length]) });
  }
  const best = options.filter((r) => !r.blocked).reduce((a, b) => (b.net > a.net ? b : a));
  const out = { options, chosen: best.route, before: { gross: me.gross, credit: me.credit, generation: me.generation, successor: me.successor, slotsLeft: back.slotsLeft, lotsHeld: act.proved.lotsHeld, remaining: back.remaining, dies: back.kills } };
  save("decision.json", out); tick("decided", { chosen: best.route, net: best.net }); return out;
}

mkdirSync("proofs", { recursive: true }); mkdirSync("spans", { recursive: true }); tick("start");
let d = await boundary(), before = null, me, job; const did = [];
{ const { market, ...rest } = d; save("scope.json", rest); }
for (let i = 0; i < 20; i++) {
  const m = d.market, now = d.time; me = m.people.find((p) => p.id === root); job = m.jobs.find((j) => j.owner === root && j.lot === need.lot);
  const sellers = m.people.filter((s) => s.role === 2 && active(s) && s.expiry > now).sort((a, b) => a.ask - b.ask || (a.id < b.id ? -1 : 1));
  const mine = m.grants.filter((g) => g.root === root && !g.revoked && g.until > now + 60);
  let step;
  if (me.retired && me.joined) {
    const x = choose(m, now); before = x.before;
    if (x.chosen === "outside") { save("result.json", { outcome: "outside", gas: 0 }); process.exit(0); }
    step = ["registry"];
  } else if (me.retired) step = me.approved ? ["rejoin", { deposit: Math.max(0, sellers[0].ask - me.credit) }] : ["steward"];
  else if (!job) {
    const s = mine.length ? m.people.find((p) => p.id === mine[0].supplier) : sellers[0], g = mine.find((g) => g.supplier === s.id);
    const v = both("decide", m, now, { price: s.ask, ceiling: 0, lot: need.lot, supplier: s.id, preferred: ZERO, ...(g ? { via: g.agent } : {}) }); assert(v.allow, v.reason);
    step = !g ? ["grant", { supplier: s.id, limit: s.ask, until: now + 600 }] : !g.accepted ? ["consent", { supplier: s.id }] : ["order", { supplier: s.id, price: s.ask, a: need.a, b: need.b, lot: need.lot }];
  } else if (job.state === 1) { assert(now <= job.expires, "undelivered"); await pause(500); }
  else if (job.state === 2) { assert(job.result === need.a + 2 && job.right === need.b + 4, "defective"); step = ["consume", { job: job.id }]; }
  else break;
  if (step) { await ask(...step); did.push(step[0]); }
  d = await boundary();
}
assert(job && job.state === 4, "no used product");
const facts = both("proved", d.market, d.time), used = d.market.grants.filter((g) => g.root === root && g.accepted).length;
save("result.json", { outcome: "used", job: job.id, price: job.price, supplier: job.supplier, did, gas, completeThrough: d.completeThrough, version: d.version, before,
  after: { gross: me.gross, remaining: LIMIT - me.gross, credit: me.credit, generation: me.generation, successor: me.successor, lotsHeld: facts.lotsHeld, slotsLeft: 6 - used, open: me.open } });
tick("done");
