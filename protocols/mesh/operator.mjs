// Protocol participants see their own mandate and authenticated links. No shared queue.
import assert from "node:assert/strict";
import { randomInt } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { setTimeout as wait } from "node:timers/promises";
import { c, me, id, get, put, log, serve, ask, hash } from "./link.mjs";
import { certified, hint, send, proof, rpc } from "./wallet.mjs";
import { plan, cut, check } from "./production.mjs";
const roster = c.roles,
  series = c.series;
const key = (n, k) => n + "-" + k + ".json";
const read = (n, k) => (existsSync(key(n, k)) ? get(key(n, k)) : null);
function keep(n, k, value) {
  const old = read(n, k);
  if (old) assert(hash(old) === hash(value));
  else put(key(n, k), value);
  return value;
}
const names = [
  "mandate",
  "customer",
  "customer",
  "customer",
  "cut",
  "cut",
  "cut",
  "schedule",
  "schedule",
  "verify",
  "verify",
  "inspect",
  "recover",
  "assemble",
  "assemble",
  "plan",
  "plan",
  "retain",
  "plan",
];
const base = [
  25000, 0, 0, 0, 142000, 142000, 142000, 115000, 115000, 82000, 82000, 54000, 45000, 55000, 55000, 36000, 36000, 32000,
  49000,
];
const capacity = [0, 0, 0, 0, 16, 16, 16, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64];
const cap = { owner: me, role: names[id], units: capacity[id], ask: base[id], lease: "one-wave", mandate: 1 };
const client = (k) => roster[series[k].buyer];
const req = (k) => {
  const { pair, n } = series[k];
  let known = read("need", pair);
  if (known) return known;
  const a = [];
  for (let i = 0; i < n; i++) {
    const length = i % 2 ? 98 - a[i - 1].length : randomInt(52, 77);
    a.push({
      length,
      grade: Math.floor(i / 2) % 2 ? "B" : "A",
      release: i % 3,
      work: [randomInt(2, 7), randomInt(2, 6)],
      due: 32 + 16 * n,
    });
  }
  return keep("need", pair, { parts: a, ceiling: randomInt(880000, 961000), nonce: randomInt(1, 2 ** 30) });
};
const preferred = (pair) => 4 + (pair < 0 ? 1 : [1, 1, 1, 2, 2, 0][pair]);
function dispatch({ from, method, data: d }) {
  if (method === "link.negotiate") return { version: "0.9.0", pin: c.pin, cap };
  const k = d.cycle;
  assert(Number.isInteger(k) && k >= 0 && k <= series.length);
  const w = series[k];
  const file = (p) => {
    const x = read(p, k);
    return x ? { value: x } : { pending: true };
  };
  switch (method) {
    case "capability.publish":
      return cap;
    case "service.probe":
      return { echo: d.nonce, retained: !!read("archive", k) };
    case "request.publish":
      assert(id >= 1 && id <= 3);
      return { max: 900000, quantity: w.n, scope: me };
    case "graph.propose": {
      assert([15, 16, 18].includes(id) && from === client(k));
      const work = d.need.parts;
      const schedule = plan(work, id === 15 ? 0 : 1);
      return {
        owner: me,
        required: ["cut", "schedule", "verify", "inspect", "recover", "retain", "assemble"],
        schedule,
        links: [
          ["reserve", "cut"],
          ["reserve", "schedule"],
          ["schedule", "verify"],
          ["cut", "verify"],
          ["verify", "consume"],
          ["consume", "settle"],
        ],
        requires: w.n,
        cost: base[id],
        expires: Date.now() + 180000,
      };
    }
    case "stage.quote":
    case "stage.counter": {
      assert(from === client(k) && d.quantity === w.n && id >= 4);
      const amount =
        base[id] + (names[id] === "cut" ? (id === preferred(w.pair) ? Math.max(0, w.pair) * 1000 : 12000) : 0);
      const minimum = amount + (method === "stage.quote" ? 1000 : 0);
      if ((id === 18 && k > 2 && d.ceiling < base[id]) || minimum > d.ceiling || d.quantity > capacity[id])
        return { withdraw: true, minimum };
      return {
        owner: id,
        scope: d.scope,
        quantity: w.n,
        minimum,
        max: minimum * w.n,
        until: Date.now() + 240000,
        condition: "reserved and independently accepted",
        renewal: k > 1,
      };
    }
    case "graph.get":
      assert(me === client(k));
      return file("graph");
    case "allocation.get":
      return file("material");
    case "schedule.get":
      return file("schedule");
    case "archive.get":
      return file("archive");
    case "charge.get":
      return file("charge");
    case "denial.get":
      return file("denied");
    case "batch.status":
      return file("batch");
    default:
      throw Error("unknown");
  }
}
serve(dispatch);
assert.throws(
  () => readFileSync("../person-" + (me === "director" ? "alpha" : "director") + "/secret"),
  (e) => ["EPERM", "EACCES"].includes(e.code),
);
setInterval(() => {
  const { userCPUTime, systemCPUTime, maxRSS } = process.resourceUsage();
  put("export/resources.json", { userCPUTime, systemCPUTime, maxRSS, uptime: process.uptime() });
}, 1000);
log("capability", cap);
const call = async (n, m, d) => (await ask(n, m, d))?.b.data;
async function fetchPart(n, m, k, h) {
  const x = (await call(n, m, { cycle: k }))?.value;
  if (!x) return null;
  if (h) assert(hash(x) === h);
  return x;
}
async function offer(k, need, s) {
  const w = series[k],
    scope = hash({ need, k }),
    quantity = w.n;
  const plans = (
    await Promise.all(
      (k <= 1 ? ["planner", "rival"] : ["rival", "standby"]).map((n) => call(n, "graph.propose", { cycle: k, need })),
    )
  ).filter(Boolean);
  if (plans.length < 2) return;
  for (const x of plans) check(need.parts, cut(need.parts), x.schedule);
  plans.sort((a, b) => a.schedule.score - b.schedule.score || a.cost - b.cost);
  const p = plans[0];
  assert(p.owner === roster[s.planner] && p.expires > Date.now());
  const ids = [4, 5, 6, s.scheduler, 9 + s.revision, 11, 12, 14, s.planner, 17, 18];
  const quotes = await Promise.all(
    ids.map(async (i) => {
      const q = { cycle: k, scope, quantity, ceiling: base[i] + 14000 };
      const first = await call(roster[i], "stage.quote", q);
      if (!first) return null;
      const response = await call(roster[i], "stage.counter", {
        ...q,
        ceiling: i === 18 ? 36000 : first.minimum - 1000,
      });
      if (!response || response.withdraw) return null;
      assert(
        response.owner === i &&
          response.scope === scope &&
          response.until > Date.now() &&
          response.max === quantity * response.minimum,
      );
      return response;
    }),
  );
  if (quotes.slice(0, -1).some((x) => !x)) return;
  const supplier = quotes
    .slice(0, 3)
    .filter((x) => s.stock[x.owner - 4] >= Math.ceil(quantity / 2))
    .sort((a, b) => a.minimum - b.minimum)[0];
  assert(supplier);
  const selected = [supplier, ...quotes.slice(3, -1)];
  const minimum = selected.reduce((a, x) => a + x.minimum, 0) + 25000 + 20000 + (k === 1 ? 75000 : 0);
  const price = minimum + 115000;
  assert(price <= need.ceiling);
  const graph = {
    k,
    need,
    plans,
    quotes,
    selected,
    supplier: supplier.owner,
    premium: supplier.minimum - 142000,
    price,
    minimum,
    maxPremium: need.ceiling - minimum,
    replace: [8, 10, 14],
    fallback: "hold irreversible work",
    stages: p.required.map((op, i) => ({
      op,
      owner: roster[selected[[0, 1, 2, 3, 4, 7, 5][i]].owner],
      due: need.parts[0].due,
      scope,
    })),
  };
  log("agreement", graph);
  return keep("graph", k, graph);
}
async function loadGraph(s) {
  const k = s.cycle,
    g = await fetchPart(client(k), "graph.get", k, s.graph);
  if (g)
    assert(
      g.price === s.price && g.k === k && g.supplier === s.machine && g.need.ceiling >= s.price && g.minimum <= g.price,
    );
  return g;
}
async function artifact(s) {
  const a = await fetchPart("vault", "archive.get", s.cycle, s.receipt);
  if (!a) return null;
  assert(hash(a.g) === s.graph && hash(a.material) === s.material && hash(a.schedule) === s.schedule);
  assert(check(a.g.need.parts, a.material, a.schedule).makespan === s.good);
  return a;
}
const once = async (name, op, args) => {
  if (read(name, 0)) return;
  const v = await send(op, args, false, false);
  keep(name, 0, { h: v.tx_hash });
};
function wants(s) {
  const k = +s.cycle,
    g = +s.stage,
    w = series[k];
  if (g === 12) return false;
  if (g === 0) return w ? id === w.buyer : id === 0;
  if (g === 1)
    return k === 0
      ? id === 0 || id === 1
      : k === 1 && Number(s.demand?.value ?? s.demand) === +s.price
        ? id === 2
        : id === 0;
  if (id === +s.machine) return !+s.allocated || (!+s.cut && +s.booked);
  if (id === +s.scheduler) return !+s.booked || (+s.cut && !+s.delivered && id === 8);
  if (id === 0) return (+s.cut && (!+s.revision || +s.scheduler === 7)) || (+s.ready && !+s.authorized);
  if (id === 17) return +s.delivered && !+s.archived;
  if (id === 9 + +s.revision)
    return +s.archived && (!+s.verified || (+s.contested && +s.paid === 2 && +s.good !== +s.claim_value));
  if (id === 11) return +s.verified && !+s.inspected;
  if (id === 12) return (+s.inspected && !+s.ready) || (+s.contested && +s.paid === 2 && +s.good === +s.claim_value);
  if (id === 14) return +s.consumed !== +s.paid;
  if (id === +s.customer || (k === 1 && id === 2)) return +s.authorized && +s.consumed !== +s.full;
  return false;
}
async function act(s) {
  const k = s.cycle,
    w = series[k],
    cycle = k;
  if (s.stage === 0) {
    if (!w) {
      const account = Number(await rpc("/accounts/" + c.addresses.director + "/balance/0x1::libra2_coin::Libra2Coin"));
      assert(account > 410000);
      log("refusal", { ceiling: 500000, minimum: 561000, slots: s.slots, account });
      return send("wind", [k]);
    }
    if (k === 1) {
      const ticket = await call("assembler", "service.probe", { cycle: k, nonce: c.pin });
      if (!ticket) return;
      log("original-assembler", ticket);
    }
    if (k === 0) {
      const all = await Promise.all(roster.slice(4).map((n) => call(n, "capability.publish", { cycle })));
      if (all.some((x) => !x)) return;
      log("registry", all);
      const bids = await Promise.all(roster.slice(1, 4).map((n) => call(n, "request.publish", { cycle })));
      if (bids.some((x) => !x)) return;
      log("bids", bids);
    }
    const graph = read("graph", k) || (await offer(k, req(k), s));
    if (!graph) return;
    return send("open", [k, id, w.n, graph.supplier, graph.price, graph.premium, hash(graph)]);
  }
  if (s.stage === 1) {
    if (k === 0) {
      if (id === 0) {
        await once("overdraw", "back", [k, s.graph, 900000]);
        keep("denied", k, { reason: "insufficient unencumbered cash" });
        return;
      }
      if (await fetchPart("director", "denial.get", k)) return send("cancel", [k]);
      return;
    }
    const g = await loadGraph(s);
    if (!g) return;
    if (id === 2) return send("join", [k, s.graph, g.price]);
    assert(s.cash >= 3200000 + s.n * 25000 && s.demand === s.n * g.price);
    return send("back", [k, s.graph, 25000]);
  }
  if (id === s.machine) {
    if (!s.allocated) {
      const g = await loadGraph(s);
      if (!g) return;
      const material = keep("material", k, cut(g.need.parts));
      log("output", { k, task: "material", h: hash(material) });
      return send("allocate", [k, s.graph, Math.ceil(s.n / 2)]);
    }
    if (k === 1) await once("duplicate", "allocate", [k, s.graph, s.allocated]);
    const g = await loadGraph(s);
    if (!g) return;
    const material = keep("material", k, cut(g.need.parts));
    return send("cut", [k, hash(material), material.pieces.reduce((a, x) => a + x.length, 0)]);
  }
  if (id === s.scheduler) {
    if (!s.booked) {
      const g = await loadGraph(s);
      if (!g) return;
      const result = keep("schedule", k, plan(g.need.parts));
      log("output", { k, task: "schedule", h: hash(result) });
      if (k === 1) await once("excess", "book", [k, s.graph, s.slots + 1]);
      return send("book", [k, s.graph, s.n]);
    }
    const g = await loadGraph(s);
    if (!g) return;
    const result = keep("schedule", k, plan(g.need.parts));
    return send("deliver", [k, hash(result), result.score]);
  }
  if (id === 0) {
    if (s.scheduler === 7) {
      if (await call("scheduler", "service.probe", { cycle, nonce: 1 })) return;
      const g = await loadGraph(s);
      if (!g || !(await call("backup", "service.probe", { cycle, nonce: s.graph }))) return;
      log("reconstruction", { graph: s.graph, material: s.material, backup: "backup" });
      return send("replace", [k, s.graph]);
    }
    if (!s.revision) {
      if (await call("review", "service.probe", { cycle, nonce: 2 })) return;
      return send("rotate", [k, 1]);
    }
    const fees = [];
    for (const [actor, op] of [
      ["watcher", "inspect"],
      ["rescue", "standby"],
    ]) {
      const q = await fetchPart(actor, "charge.get", k);
      if (!q) return;
      const v = await proof(q.h);
      assert(
        v.success &&
          v.function === op &&
          v.state.cycle === k &&
          v.state.receipt === s.receipt &&
          "0x" + v.payer === c.addresses[actor],
      );
      fees.push(Math.min(10000, v.gas));
    }
    return send("attest", [k, ...fees, s.receipt]);
  }
  if (id === 17) {
    const g = await loadGraph(s);
    const [material, schedule] = await Promise.all([
      fetchPart(roster[s.machine], "allocation.get", k, s.material),
      fetchPart(roster[s.scheduler], "schedule.get", k, s.schedule),
    ]);
    if (!g || !material || !schedule) return;
    check(g.need.parts, material, schedule);
    const a = keep("archive", k, { g, material, schedule });
    return send("archive", [k, hash(a)]);
  }
  if (id === 14) {
    const due = s.consumed ^ s.paid;
    if (k === 1 && due === 2) await once("invalid-batch", "settle", [k, 3]);
    const mask = w.batch ? due : due & -due;
    const v = await send("settle", [k, mask], k === 1 && mask === 2);
    put(key("batch", k), { h: v.tx_hash, paid: v.state.paid });
    if (k === 1 && mask === 2) await once("twice", "settle", [k, mask]);
    return;
  }
  if (k === 1 && id === 1 && (s.contested || s.consumed & 1)) return;
  if (k === 1 && id === 2 && s.consumed & 2) return;
  const a = await artifact(s);
  if (!a) return;
  if (id === 10) {
    if (s.contested) return send("correct", [k, s.revision, s.receipt, s.good]);
    if (k === 1) await once("stale", "verify", [k, 0, s.receipt, s.good]);
    return send("verify", [k, s.revision, s.receipt, s.good + (k === 1 ? 1 : 0)]);
  }
  if (id === 11) {
    if (k === 2) await once("incorrect", "inspect", [k, s.receipt, s.good, 1]);
    const v = await send("inspect", [k, s.receipt, s.good, Number(s.good !== s.claim_value)]);
    return keep("charge", k, { h: v.tx_hash });
  }
  if (id === 12) {
    if (s.ready) return send("resolve", [k, s.good, s.receipt]);
    if (k === 1) await once("expired", "standby", [k, s.receipt, 1]);
    const v = await send("standby", [k, s.receipt, s.expiry]);
    return keep("charge", k, { h: v.tx_hash });
  }
  assert(id === s.customer || (k === 1 && id === 2));
  const mask = k === 1 ? id : s.full;
  const result = a.schedule.seq.filter((x) => mask & (1 << x.i)).map((x) => [x.m, x.start, x.end, x.i, x.j]);
  put("export/consumed-" + k + ".json", { mask, receipt: s.receipt, result });
  return send("consume", [k, mask, s.receipt]);
}
if (existsSync("pending.json")) {
  const { q } = get("pending.json");
  await send(q.op, q.args, q.lost);
}
if (me === "publisher" && !existsSync("formed.json")) {
  await send("form", [c.pin, c.charter, roster.map((r) => c.addresses[r])]);
  put("formed.json", true);
}
let last = -1;
for (;;) {
  await wait(310 + randomInt(160));
  const a = await hint().catch(() => null);
  if (!a || last === a.tick || !wants(a)) continue;
  let s;
  try {
    s = await certified(a);
  } catch (e) {
    log("retry", String(e).slice(0, 160));
    continue;
  }
  if (wants(s)) {
    const res = await act(s);
    if (res) last = a.tick;
  }
}
