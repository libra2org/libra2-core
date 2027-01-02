// ALink/24 safe-action calculator, JavaScript path. Written separately from safe.py.
// Reads one JSON request on stdin: {op, market, root, proposal?, time?, charter?, policy?}.
// Every number is an exact non-negative integer below 2^53. Nothing here signs.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const LIMIT = 1000000, SPONSOR = 3000000, OPEN = 2, BUSY = 3, JOBS = 96, FLOOR = 3200000, PROTECTED = 240000;
const PRICE_MIN = 120000, PRICE_MAX = 450000, CEILING_MAX = 200000, LOTS = 6;
const ZERO = "0".repeat(64);

class Refusal extends Error {}
const need = (ok, why) => { if (!ok) throw new Refusal(why || "invalid evidence"); };
const int = (v, top = Number.MAX_SAFE_INTEGER) => { need(Number.isSafeInteger(v) && v >= 0 && v <= top, "integer"); return v; };
const single = (rows, key, value) => { const f = rows.filter((r) => r[key] === value); need(f.length === 1, "missing or ambiguous " + key); return f[0]; };
const active = (p) => p.joined && !p.retired && !p.recovering;
const lotsHeld = (rows) => [...new Set(rows.filter((r) => r.stage === 1 && (r.state !== 5 || r.review !== 0)).map((r) => r.lot))].sort((a, b) => a - b);

function grantState(g, person, time) {
  if (g.revoked) return "revoked";
  if (!g.accepted) return "unaccepted";
  if (g.generation !== person.generation) return "prior-generation";
  if (time !== null && time !== undefined && g.until <= time) return "expired";
  if (!active(person)) return "principal-inactive";
  return "live";
}

function proved(m, root) {
  need(m.jobs.length === m.covers.length, "cover rows");
  const p = single(m.people, "id", root);
  const rows = [];
  m.jobs.forEach((j, i) => {
    if (j.root !== root) return;
    const c = m.covers[i];
    need((j.state < 4) === (c.closed === 0), "closure flag");
    rows.push({ job: j.id, worker: j.worker, supplier: j.supplier, lot: j.lot, stage: j.stage, state: j.state, price: j.price, coverage: c.ceiling, exposure: j.price + c.ceiling, locked: j.state < 4 ? j.price + c.ceiling : 0, review: j.review, expires: j.expires, winner: c.winner });
  });
  const gross = rows.reduce((a, r) => a + r.exposure, 0);
  need(p.gross >= gross && p.open === rows.filter((r) => r.state < 4).length, "row totals");
  return { principal: root, generation: p.generation, controller: p.controller, successor: p.successor, live: active(p), gross: p.gross, credit: p.credit, open: p.open, rows, lotsHeld: lotsHeld(rows), groupGross: m.people.reduce((a, x) => a + x.gross, 0), reserve: m.reserve, bonds: m.bonds, protected: m.protected, jobs: m.jobs.length, escrow: m.escrow, contingent: m.contingent };
}

function hiddenFor(m, person, time, charter, policy) {
  const out = [];
  // The common mandate binds every hidden order too: nothing executes above the shared cap.
  const left = Math.min(Math.max(0, LIMIT - person.gross), Math.max(0, SPONSOR - m.people.reduce((a, x) => a + x.gross, 0)));
  for (const g of m.grants) {
    if (g.root !== person.id) continue;
    let state = grantState(g, person, time);
    let room = Math.min(Math.max(0, g.limit - g.used), left, person.credit);
    let lots = Array.from({ length: LOTS }, (_, i) => i);
    if (policy && policy.workers && policy.workers[g.agent]) {
      const rule = policy.workers[g.agent];
      room = Math.min(room, int(rule.maxExposure));
      lots = [...new Set(rule.lots.map((x) => int(x, LOTS - 1)))].sort((a, b) => a - b);
    }
    // A grant binds one supplier whose first-cut ask is fixed at join and whose offer expires:
    // a hidden order costs at least that ask, at most ask plus the largest call ceiling, and
    // cannot execute after the offer expires.
    const seller = m.people.filter((x) => x.id === g.supplier);
    const ask = seller.length === 1 && seller[0].role === 2 && active(seller[0]) && (time === null || time === undefined || seller[0].expiry > time) ? seller[0].ask : null;
    if (state === "live" && ask === null) state = "supplier-inactive";
    if (state !== "live" || room < Math.max(PRICE_MIN, ask)) { out.push({ agent: g.agent, supplier: g.supplier, state, headroom: 0, orders: 0, slots: 0, lots: [], until: g.until }); continue; }
    const orders = charter === "exit" ? 1 : Math.min(OPEN, Math.floor(room / ask));
    const headroom = Math.min(room, orders * (ask + CEILING_MAX));
    // Under the exit charter a worker with an open first cut can place a hidden one only after that row closes.
    const slots = charter === "exit" && m.jobs.some((j) => j.worker === g.agent && j.stage === 1 && j.state < 4) ? 0 : orders;
    out.push({ agent: g.agent, supplier: g.supplier, state, headroom, orders, slots, lots, until: g.until });
  }
  return out;
}

function possible(m, root, time = null, charter = "exit", policy = null) {
  const p = single(m.people, "id", root);
  if (policy) need(policy.principal === root && policy.pin === m.pin, "policy binding");
  const mine = hiddenFor(m, p, time, charter, policy);
  const sum = (xs, k) => xs.reduce((a, x) => a + x[k], 0);
  const rootHidden = Math.min(sum(mine, "headroom"), Math.max(0, LIMIT - p.gross), p.credit);
  let others = 0;
  for (const q of m.people) if (q.id !== root) others += Math.min(sum(hiddenFor(m, q, time, charter, null), "headroom"), Math.max(0, LIMIT - q.gross), q.credit);
  const groupGross = m.people.reduce((a, x) => a + x.gross, 0);
  const groupHidden = Math.min(others, Math.max(0, SPONSOR - groupGross));
  const lots = [...new Set(mine.flatMap((h) => h.lots))].sort((a, b) => a - b);
  const suppliers = {};
  for (const h of mine) if (h.orders) suppliers[h.supplier] = (suppliers[h.supplier] || 0) + h.orders;
  const barrier = mine.filter((h) => h.state === "live").map((h) => h.until);
  return { grants: mine, rootHidden, groupHidden, openHidden: Math.min(Math.max(0, OPEN - p.open), sum(mine, "slots")), lotsHidden: lots, suppliersHidden: suppliers, barrier: barrier.length ? Math.max(...barrier) : null, lateSubmission: barrier.length > 0 };
}

function decide(m, root, proposal, time = null, charter = "exit", policy = null) {
  const p = single(m.people, "id", root);
  const facts = proved(m, root);
  const could = possible(m, root, time, charter, policy);
  const price = int(proposal.price), ceiling = int(proposal.ceiling), lot = int(proposal.lot);
  const exposure = price + ceiling;
  const bounds = { exposure, rootRemaining: LIMIT - p.gross - could.rootHidden, groupRemaining: SPONSOR - facts.groupGross - could.rootHidden - could.groupHidden, creditRemaining: p.credit - could.rootHidden, openFree: OPEN - p.open - could.openHidden, lotsFree: Array.from({ length: LOTS }, (_, i) => i).filter((x) => !facts.lotsHeld.includes(x) && !could.lotsHidden.includes(x)) };
  const refuse = (reason, missingFact) => ({ allow: false, reason, missingFact, bounds, proved: facts, possible: could });
  try {
    need(facts.live && p.role === 1, "principal is not an active customer");
    need(price >= PRICE_MIN && price <= PRICE_MAX && ceiling <= CEILING_MAX, "price or ceiling outside charter");
    const s = single(m.people, "id", proposal.supplier);
    need(active(s) && s.role === 2, "supplier inactive");
    need(s.ask === price, "price is not the supplier's current ask");
    need(time === null || time === undefined || s.expiry > time, "supplier offer expired");
    if (ceiling) { const b = single(m.bids, "keeper", proposal.preferred); need(b.price === ceiling && (time === null || time === undefined || b.until > time), "keeper quote mismatch or expired"); }
    need(lot < LOTS, "lot outside charter");
  } catch (e) { if (e instanceof Refusal) return refuse(e.message, "quote eligibility"); throw e; }
  if (facts.lotsHeld.includes(lot)) return refuse("exclusive right already consumed for this lot", "a proved row holds lot " + lot);
  if (could.lotsHidden.includes(lot)) return refuse("lot possibly reserved by an unresolved authorization", "revocation, expiry past " + could.barrier + " or a proved booking for the hidden order");
  if (bounds.openFree < 1) return refuse("an open purchase slot may still be consumed", "proof that hidden orders cannot execute");
  const busy = m.jobs.filter((j) => j.supplier === proposal.supplier && j.state < 4).length + (could.suppliersHidden[proposal.supplier] || 0);
  if (busy + 1 > BUSY) return refuse("supplier capacity may be consumed by hidden orders", "supplier capacity proof");
  if (exposure > bounds.rootRemaining) return refuse("exposure exceeds the lifetime gross lower bound", "a proved outcome for the hidden authorization worth " + could.rootHidden);
  if (exposure > bounds.groupRemaining) return refuse("exposure exceeds the common mandate lower bound", "group headroom proof");
  if (exposure > bounds.creditRemaining) return refuse("exposure exceeds liquid credit after hidden debits", "credit proof");
  if (facts.jobs + 1 + could.openHidden > JOBS) return refuse("job table may fill", "capacity proof");
  if (facts.reserve < FLOOR + Math.floor(price / 8) || facts.protected !== PROTECTED) return refuse("office reserve or protected amount outside charter", "reserve proof");
  const s = single(m.people, "id", proposal.supplier);
  const expiryBound = ceiling ? Math.min(s.expiry, single(m.bids, "keeper", proposal.preferred).until) : s.expiry;
  return { allow: true, reason: "every invariant holds in every admissible history", enforcement: "institution::lot::book at execution, chain 4", bounds, proved: facts, possible: could, expiryBound };
}

function actions(m, root, time = null, charter = "exit", policy = null) {
  const facts = proved(m, root), could = possible(m, root, time, charter, policy);
  const out = [];
  for (const r of facts.rows) {
    if (r.state === 2) out.push({ action: "consume-or-hold", job: r.job, bound: r.price, enforcement: "controller signature", expiry: r.review });
    if (r.state === 1) out.push({ action: "await-delivery", job: r.job, bound: r.exposure, expiry: r.expires, remedy: "refund after expiry" });
    if (r.state === 3) out.push({ action: "resolve", job: r.job, bound: r.coverage, enforcement: "anyone" });
  }
  for (const h of could.grants) if (h.state === "live") out.push({ action: "revoke-worker", worker: h.agent, removes: h.headroom, enforcement: "controller signature", alternative: "wait until " + h.until });
  const best = LIMIT - facts.gross - could.rootHidden;
  for (const s of m.people) {
    if (!(s.role === 2 && active(s) && (time === null || time === undefined || s.expiry > time))) continue;
    for (let lot = 0; lot < LOTS; lot++) {
      const d = decide(m, root, { price: s.ask, ceiling: 0, lot, supplier: s.id, preferred: ZERO }, time, charter, policy);
      if (d.allow) out.push({ action: "order", supplier: s.id, lot, price: s.ask, bound: best, expiry: s.expiry, enforcement: d.enforcement });
    }
  }
  if (could.barrier) out.push({ action: "wait", until: could.barrier, unlocks: could.rootHidden, evidence: "authenticated ledger time past the last live grant" });
  return { proved: facts, possible: could, actions: out };
}

export { proved, possible, decide, actions, Refusal, LIMIT, SPONSOR };

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split("/").pop())) {
  const raw = readFileSync(0, "utf8");
  assert(raw.length <= 4 * 1024 * 1024);
  const q = JSON.parse(raw);
  const time = q.time ?? null, charter = q.charter ?? "exit", policy = q.policy ?? null;
  let out;
  try {
    if ((q.op ?? "decide") === "decide") out = decide(q.market, q.root, q.proposal, time, charter, policy);
    else if (q.op === "actions") out = actions(q.market, q.root, time, charter, policy);
    else if (q.op === "possible") out = possible(q.market, q.root, time, charter, policy);
    else out = proved(q.market, q.root);
  } catch (e) { if (!(e instanceof Refusal)) throw e; out = { allow: false, quarantine: true, reason: e.message }; }
  const canon = (v) => Array.isArray(v) ? v.map(canon) : v && typeof v === "object" ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, canon(v[k])])) : v;
  process.stdout.write(JSON.stringify(canon(out)) + "\n");
}
