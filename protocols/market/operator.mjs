// Each process has one mandate and one key. The observer has neither.
import { c, me, id, get, put, hash, ask, serve, log } from "./link.mjs";
import { rpc, hint, certified, send } from "./wallet.mjs";
import { cut, plan, check } from "../mesh/production.mjs";
import { randomInt as rand, randomUUID } from "node:crypto";
import { existsSync as has } from "node:fs";
import assert from "node:assert/strict";
import { setTimeout as sleep } from "node:timers/promises";

import { execFileSync } from "node:child_process";
const decide = (role, ...input) =>
  Number(
    execFileSync(c.decision[0], [...c.decision.slice(1), "1.0.0-rc.1", role, ...input.map(String)], { timeout: 8000 })
      .toString()
      .trim(),
  );
const names = c.roles,
  owner = (i, g) => (i % 3 === 0 && g ? 12 : (i % 3) + 1);
const scored = (p) => p > 0 && p < 6,
  filename = (i) => "offer-" + i + ".json";
const once = (path, f) => {
  if (!has(path)) put(path, f());
  return get(path);
};
const clock = async () => Math.floor(Number((await rpc("")).ledger_timestamp) / 1e6);
const balance = async () => Number(await rpc("/accounts/" + c.addresses[me] + "/balance/0x1::libra2_coin::Libra2Coin"));
const request = async (n, m, x) => (await ask(names[n], m, x))?.b.data;
const cost = rand(93000, 174000);
let board;
function quote(q) {
  const { i, kind, method, part } = q,
    p = Math.floor(i / 9);
  const history = board?.items.filter((r) => +r.seller === id && +r.state < 10).length ?? 0;
  const units = Number(board?.stock[id - 4] ?? 32);
  const production = cost + part.length * 230 + rand(0, 43000);
  const costs = {
    production,
    opportunity: history * 4000 + Math.max(0, 20 - units) * 900,
    capital: 4200,
    delivery: rand(5000, 15000),
    verification: 105000,
    gas: 26000,
    readiness: kind === 2 ? rand(10000, 24000) : 0,
  };
  const floor = Object.values(costs).reduce((a, x) => a + x) - costs.readiness;
  const fee = kind === 2 ? costs.readiness + 5000 : 0;
  const prior = has("participation.json") ? get("participation.json") : { won: 0, seen: 0 };
  const margin = Math.max(6500, rand(18000, 60000) + prior.won * 1600 - prior.seen * 1100);
  const refuse = !units || history >= 5 || floor > 650000 || (scored(p) && rand(100) < 9);
  const bid = {
    i,
    seller: id,
    kind,
    part,
    method,
    price: scored(p) ? decide("sell", kind, floor, margin, fee) : 535000,
    fee: scored(p) ? fee : kind === 2 ? 30000 : 0,
    nonce: randomUUID(),
    refuse,
  };
  log("pricing", { bid, costs, floor, prior, units, history });
  return { floor, bid };
}
function dispatch({ from, method, data: q }) {
  const { i } = q,
    p = Math.floor(i / 9);
  assert(Number.isSafeInteger(i) && i >= 0 && i < 72);
  const buyer = names[owner(i, p === 0 ? 0 : 1)];
  if (method === "demand.draw") {
    assert(id === 16 + (i % 3) && from === names[owner(i, 1)] && board?.period === String(p) && +board.frozen > 0);
    return once("draw-" + i, () => ({ need: rand(100) < q.chance, nonce: randomUUID() }));
  }
  if (method === "agreement.get") {
    assert(names.slice(4, 8).includes(from));
    const t = get("terms-" + i);
    assert(t.seller === names.indexOf(from));
    return t;
  }
  assert(id >= 4 && id <= 7);
  if (method === "delivery.get") {
    assert([names[owner(i, 1)], ...names.slice(8, 11)].includes(from));
    return get("work-" + i);
  }
  assert(from === buyer);
  if (method === "capacity.list")
    return {
      seller: id,
      grade: "A",
      units: Number(board?.stock[id - 4] ?? 32),
      current: 5,
      future: 5,
      terms: "one bar, two operations",
    };
  const path = filename(i);
  if (["quote.request", "price.get", "offer.commit"].includes(method)) {
    assert(q.part.grade === "A" && q.part.length > 0 && q.part.length < 100 && q.kind >= 0 && q.kind <= 2);
    const { bid } = once(path, () => quote(q));
    return method === "offer.commit" ? hash(bid) : bid;
  }
  const x = get(path);
  if (method === "offer.reveal") return x.bid;
  assert(method === "quote.counter" && x.bid.method === 1 && Number.isSafeInteger(q.price));
  if (!x.counter) {
    x.counter = { ...x.bid, price: Math.max(x.floor, Math.min(x.bid.price, q.price)) };
    put(path, x);
  }
  return x.counter;
}
serve(dispatch);
async function procure(s, i, replace = false) {
  const p = s.period,
    live = scored(p),
    paired = p >= 6,
    start = Date.now();
  const need = once("need-" + (paired ? 54 + (i % 9) : i), () => ({
    part: { length: rand(12, 92), grade: "A", release: 0, work: [rand(2, 14), rand(3, 16)], due: 90 },
    value: rand(340000, 855000),
    local: rand(365000, 795000),
    signal: rand(5, 96),
    deadline: rand(5000, 60000),
    method: rand(3),
  }));
  const { part, value, local, deadline, signal } = need;
  const method = live ? need.method : 1;
  const memory = has("errors") ? get("errors") : 0;
  const forecast = i === 5 ? 96 : i === 3 ? 4 : Math.max(2, Math.min(98, signal + memory));
  const kind = live ? (forecast >= 83 ? 1 : forecast > 34 ? 2 : 0) : [0, 3, 5].includes(i) ? 2 : i >= 54 ? 0 : 1;
  const cash = await balance();
  const limit = Math.min(650000, cash - 3200000 - 1000000, local + deadline, value + deadline);
  log("forecast", { i, need, forecast, kind, cash, limit, method, live, replace });
  const candidates = live
    ? [4, 5, 6, 7].filter((n) => s.admitted & (1 << n))
    : replace
      ? [5, 6]
      : [(paired ? 5 : 4) + Math.floor((i % 9) / 3)];
  const bids = [],
    commits = [];
  for (const n of candidates) {
    const cap = await request(n, "capacity.list", { i });
    if (!cap?.units) continue;
    const b = await request(n, ["price.get", "quote.request", "offer.commit"][method], { i, kind, part, method });
    if (!b) continue;
    if (method === 2) {
      commits.push([n, b]);
      continue;
    }
    const t =
      method === 1 && live && !b.refuse
        ? await request(n, "quote.counter", { i, price: Math.min(limit, b.price - 13000) })
        : b;
    if (t && t.seller === n) bids.push(t);
  }
  for (const [n, h] of commits) {
    const t = await request(n, "offer.reveal", { i });
    if (t && hash(t) === h && t.seller === n) bids.push(t);
  }
  const eligible = bids.filter(
    (b) =>
      !b.refuse &&
      b.i === i &&
      b.kind === kind &&
      hash(b.part) === hash(part) &&
      Number.isSafeInteger(b.price) &&
      Number.isSafeInteger(b.fee) &&
      b.price >= 220000 &&
      b.price <= 650000 &&
      b.fee >= 0 &&
      b.fee <= 50000 &&
      (!live ||
        (b.price + b.fee <= limit &&
          (kind !== 0 || forecast >= 20) &&
          (kind !== 2 || forecast * (value + deadline - b.price) > 100 * b.fee))),
  );
  eligible.sort((a, b) => a.price + a.fee - b.price - b.fee || a.seller - b.seller);
  const t = eligible[0];
  if (live) {
    const chosen = decide(
      "buy",
      kind,
      Math.max(0, limit),
      forecast,
      value + deadline,
      ...bids.filter((b) => !b.refuse).flatMap((b) => [b.seller, b.price, b.fee]),
    );
    assert(chosen === (t?.seller ?? 0));
  }
  log("decision", { i, start, bids, commits, live, kind, forecast, method, limit, replace, selected: t ?? null });
  if (!t) {
    assert(live);
    return send("abstain", [i, s.generation]);
  }
  put("terms-" + i, t);
  return replace
    ? send("replace", [i, s.generation, t.seller, hash(t)])
    : send("order", [i, s.generation, t.seller, kind, t.price, t.fee, hash(t)]);
}
async function observe(i) {
  const need = get("need-" + i),
    chance = need.signal;
  const result = await request(16 + (i % 3), "demand.draw", { i, chance });
  if (!result) return null;
  if (!has("result-" + i)) {
    const err = (result.need ? 100 : 0) - chance;
    put("errors", Math.round(err / 5));
    put("result-" + i, result);
    log("revealed", { i, ...result });
  }
  return result.need;
}
async function book(s, i, r) {
  const t = await request(owner(i, s.period > 0), "agreement.get", { i });
  if (!t) return;
  const x = get(filename(i));
  assert(
    hash(t) === r.terms &&
      hash(x.counter ?? x.bid) === hash(t) &&
      !t.refuse &&
      t.price >= x.floor &&
      t.price === r.price &&
      t.fee === r.fee,
  );
  put("signed-" + i, t);
  let lane = 0;
  while (s.busy[id - 4] & (1 << lane)) lane++;
  if (!s.period && id === 5 && lane === 1) await send("book", [i, r.rev, 0, r.terms], false, false);
  await send("book", [i, r.rev, lane, r.terms]);
}
function make(i, r) {
  const t = get("signed-" + i),
    parts = [t.part];
  const art = { i, t, g: { need: { parts } }, material: cut(parts), schedule: plan(parts) };
  const a = check(parts, art.material, art.schedule);
  put("work-" + i, art);
  return send("deliver", [i, r.rev, hash(art), a.pieces, a.makespan]);
}
async function verify(i, r) {
  const art = await request(r.seller, "delivery.get", { i });
  if (!art) return;
  assert(
    art.i === i && hash(art) === r.artifact && hash(art.t) === r.terms && hash([art.t.part]) === hash(art.g.need.parts),
  );
  const { pieces, makespan } = check(art.g.need.parts, art.material, art.schedule);
  assert(pieces === r.length && makespan === r.score);
  if (id === 8) return send("review", [i, r.artifact, r.score + Number(i === 4)]);
  if (id === 9) return send("inspect", [i, r.artifact, r.score]);
  if (id === 10) return send("restore", [i, r.artifact, r.score]);
  const actual = scored(Math.floor(i / 9)) ? await observe(i) : true;
  if (actual === null) return;
  const output = { art, actual, receipt: hash(art), stock: 100 - pieces - 1, finished: pieces, complete: makespan };
  once("used-" + i, () => output);
  log("consumed", output);
  return send("consume", [i, 1, r.artifact]);
}
// The REST hint can only schedule a proof read. Re-evaluate each transition
// against that read before signing. Ledger time controls deadlines.
function next(s, now) {
  const p = +s.period,
    g = +s.generation,
    locked = +s.frozen;
  if (p >= 8) return;
  const rows = s.items.slice(0, scored(p) ? 3 : 9);
  if (p === 2 && !(+s.admitted & 128)) return id === 15 ? () => send("admit", [p, c.charter]) : null;
  if (id === (g ? 13 : 0)) {
    if (!locked && rows.every((r) => +r.state >= 2)) return () => send("lock_window", [p]);
    if (locked && +s.active === 0) return () => send("advance", [p]);
  }
  if (p === 0 && locked && !g) {
    if (id === 4 && +rows[0].state === 2) return () => send("ready", [0, +rows[0].rev]);
    if (id === 14 && +rows[0].state === 3 && now >= locked + 12) return () => send("succeed", [1]);
    return;
  }
  if (!p && g && id === 5 && +rows[5].state === 2) return () => send("ready", [5, +rows[5].rev]);
  if (!p && g && id === 5 && +rows[4].state === 2) return () => send("ready", [4, +rows[4].rev]);
  if (!p && g && id === 5 && +rows[4].state === 4) return () => make(4, rows[4]);
  for (const [j, r] of rows.entries()) {
    const i = p * 9 + j,
      stage = +r.state;
    if (stage >= 10) continue;
    if (id === owner(i, g)) {
      if (!stage) return () => procure(s, i);
      if (g && stage === 2 && +r.seller === 4) return () => procure(s, i, true);
      if (stage === 3 && i !== 0 && i !== 5)
        return async () => {
          const use = i === 3 || (await observe(i));
          if (use === null) return;
          if (i === 3) await send("exercise", [i, 0, r.terms], false, false);
          if (use) {
            await send("exercise", [i, g, r.terms]);
            if (i === 3) await send("exercise", [i, g, r.terms], false, false);
          } else await send("cancel", [i, g]);
        };
      if (stage === 8) return () => verify(i, r);
    }
    if (stage && id === +r.seller) {
      if (stage === 1) return () => book(s, i, r);
      if (stage === 2 && locked) return () => send("ready", [i, r.rev]);
      if (stage === 4) return () => make(i, r);
    }
    if (
      (id === 8 && stage === 5) ||
      (id === 9 && stage === 6) ||
      (id === 10 && stage === 7 && rows.some((x) => +x.state === 10))
    )
      return () => verify(i, r);
    if (id === 10 && stage > 0 && stage <= 4 && now > +r.until) return () => send("cancel", [i, g]);
  }
  if (id === 11) {
    const ready = rows.map((r, j) => (+r.state === 9 ? 1 << j : 0)).filter(Boolean);
    if (!ready.length) return;
    const batch = p >= 6 && c.series[p - 6];
    if (batch && ready.length < rows.length && now < locked + 90) return;
    const mask = batch ? ready.reduce((a, x) => a + x) : ready[0];
    return async () => {
      const loss = p === 0 && !has("recover");
      await send("settle", [p, mask], loss);
      if (loss) {
        put("recover", true);
        await send("settle", [p, mask], false, false);
      }
    };
  }
}
if (has("pending.json")) {
  const { q } = get("pending.json");
  await send(q.op, q.args, q.lost);
}
if (me === "publisher" && !has("formed")) {
  await sleep(1400);
  await send("form", [c.pin, c.charter, names.map((n) => c.addresses[n])]);
  put("formed", true);
}
let previous = -1;
while (id >= 0) {
  await sleep(250 + rand(160));
  const a = await hint().catch(() => null);
  if (!a) continue;
  board = a;
  if (id >= 4 && id <= 7 && previous !== +a.period) {
    if (previous > 0 && previous < 6) {
      const prior = has("participation.json") ? get("participation.json") : { won: 0, seen: 0 };
      for (let i = previous * 9; i < previous * 9 + 3; i++) {
        prior.seen += Number(has(filename(i)));
        prior.won += Number(has("work-" + i));
      }
      put("participation.json", prior);
    }
    previous = +a.period;
  }
  if (+a.period >= 8) break;
  if (id >= 16) continue;
  const now = [10, 14].includes(id) ? await clock().catch(() => 0) : 0;
  if (!next(a, now)) continue;
  let s;
  try {
    s = await certified(a);
  } catch (e) {
    log("retry", String(e).slice(0, 160));
    continue;
  }
  const action = next(s, now);
  if (action) await action();
}
