// Independent, event-driven policies. No coordinator callbacks or shared mailboxes.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { setTimeout as wait } from "node:timers/promises";
import { c, me, id, get, put, log, serve, ask, hash } from "./link.mjs";
import { send, certified, hint, rpc } from "./wallet.mjs";

const role = (i) => c.roles[i],
  plan = (a, b, c) =>
    [a, b, c].map((v, i) => ({ single: i, time: Math.max(v, a + b + c - v) })).sort((a, b) => a.time - b.time)[0];
const rates = [0, 0, 0, 0, 135000, 145000, 158000, 63000, 82000, 104000];

const key = (s) => (s.provider === 8 ? 9 + s.revision : s.provider);
const args = (s) => [s.a, s.b, s.c];
const duty = (s) => ({ cycle: s.cycle, work: args(s), result: s.result, contract: s.contract });
const vault = (i) => "evidence-" + i + ".json";
const quote = (i, n) => rates[i] + n * 3500 + (i === 8 && n >= 2 ? 9000 : 0);
function dispatch({ from, method, data: d }) {
  if (method === "link.negotiate")
    return {
      version: "0.8.0",
      role: me,
      capability: id >= 4 && id <= 6 ? "schedule" : "review-retain",
      proof: "quorum",
      pin: c.pin,
    };
  const n = d.cycle;
  assert(Number.isSafeInteger(n) && n >= 0 && n <= 4);
  switch (method) {
    case "gateway.discover":
      assert(["coordinator", "sponsor", "west", "north"].includes(me));
      return { machines: [4, 5, 6], reviews: [7, 8, 9], epoch: n };
    case "service.quote":
    case "service.renew":
      assert((from === "director" || ["alpha", "beta", "gamma"].includes(from)) && id >= 4 && id <= 9);
      if (id === 9 && n >= 3 && quote(id, n) < 130000) return { withdraw: true, minimum: 130000 };
      return {
        owner: id,
        cycle: n,
        price: n === 4 ? 420000 : quote(id, n),
        slots: 1,
        measurement: id < 7 ? "optimal makespan" : "retention challenge + verified output",
        expires: Date.now() + 180000,
      };
    case "service.probe":
      assert(id >= 7 && id <= 9);
      return { echo: d.nonce, provider: id, retained: existsSync(vault(n)) };
    case "evidence.retain":
      assert(id >= 7 && id <= 9 && from === role(d.machine) && d.machine >= 4 && d.machine <= 6);
      assert(!existsSync(vault(n)) || hash(get(vault(n))) === hash(d));
      put(vault(n), d);
      return { digest: hash(d) };
    case "evidence.retrieve":
    case "agreement.recover":
      assert(id >= 7 && id <= 9);
      return existsSync(vault(n)) ? get(vault(n)) : { absent: true };
    case "asset.status":
      assert(existsSync("status.json"));
      return get("status.json");
    case "service.cancel":
      assert(from === "director");
      return { cycle: n, noFutureRenewal: true };
    default:
      throw Error("method");
  }
}
serve(dispatch);
const anchor = Date.now();
setInterval(() => {
  const { userCPUTime, systemCPUTime, maxRSS } = process.resourceUsage();
  put("export/resources.json", { userCPUTime, systemCPUTime, maxRSS, uptimeMs: Date.now() - anchor });
}, 1000);
if (c.profile === "local") {
  assert.throws(
    () => readFileSync("../person-" + (me === "director" ? "alpha" : "director") + "/secret"),
    (e) => e.code === "EPERM" || e.code === "EACCES",
  );
}
log("ready", { me, lang: c.lang[me], process: process.pid });
async function offers(list, n) {
  const a = await Promise.all(
    list.map(async (i) => {
      const peer = role(i),
        hello = await ask(peer, "link.negotiate", {});
      if (!hello || hello.b.data.proof !== "quorum") return null;
      const r = await ask(peer, n ? "service.renew" : "service.quote", { cycle: n });
      if (!r || r.b.data.withdraw) return null;
      const v = r.b.data;
      assert(v.owner === i && v.cycle === n && v.expires > Date.now() && Number.isSafeInteger(v.price) && v.price > 0);
      const probe = i < 7 ? null : await ask(peer, "service.probe", { cycle: n, nonce: hash(r) });
      if (i >= 7 && probe?.b.data.echo !== hash(r)) return null;
      return { i, price: v.price, receipt: r, probe };
    }),
  );
  return a.filter(Boolean).sort((a, b) => a.price - b.price);
}
function will(s) {
  const n = +s.cycle,
    g = +s.stage,
    r = +s.revision;
  if (me === "west")
    return (
      (n === 0 && g === 1 && r === 0) ||
      (n === 1 &&
        ((g === 4 && r === 1) ||
          (g === 5 && +s.provider === 8 && r === 2) ||
          (g === 6 && r === 3) ||
          (g === 7 && r === 4) ||
          (g === 8 && r === 5))) ||
      (n === 2 && g === 1 && r === 6)
    );
  if (id === 0) return [0, 2, 3].includes(g) || (g === 5 && n === 1 && +s.provider === 7) || (g === 1 && n === 4);
  if (id >= 1 && id <= 3)
    return (g === 1 && n < 4 && id === 1 + (n % 3) && r > 0 && (n !== 2 || r === 7)) || (g === 9 && +s.customer === id);
  if (id >= 4 && id <= 6)
    return id === +s.machine && ((g === 4 && (n !== 1 || r === 2)) || (g === 5 && (n !== 1 || r === 3)));
  if (id === 17) return g === 7 && (n !== 1 || r === 5);
  if (id === 18) return (g === 8 && (n !== 1 || r === 6)) || g === 10;
  if (g === 6 && id === key({ provider: +s.provider, revision: r }) && (n !== 1 || r === 4)) return true;
  return id === 13 && n === 2 && g === 1 && r === 7 && !existsSync("obsolete.json");
}
async function act(s) {
  const { tick: t, cycle: n, revision: r, stage: g } = s;
  put("status.json", { cycle: n, stage: g, revision: r, tick: t });
  if (me === "west") {
    if (n === 2 && r === 6) {
      // Certified state was recovered from the relay's ledger write, never its journal.
      assert(s.income >= 1620000 && s.demand === 0 && s.costs === 0);
      log("recovered-sale", { cycle: n - 1, tick: t, revenue: s.income });
    }
    return send("rotate", [t, r + 1]);
  }
  if (id === 0) {
    if (g === 0) return send("restrict", [t]);
    if (g === 3) return send("fund", [t]);
    const bal = Number(await rpc("/accounts/" + c.addresses.director + "/balance/0x1::libra2_coin::Libra2Coin"));
    const budget = {
      cash: s.cash,
      gas: bal,
      protected: 3200000,
      claim: s.claim,
      maximumFee: 70000,
      shutdown: 10000,
      exposure: s.costs,
    };
    if (g === 1) {
      const prices = await offers([6, 8, 9], n);
      const refused = prices.reduce((a, p) => a + p.price, 0) > 600000;
      assert(refused);
      const remaining = bal - 80000;
      const required = 9 * budget.maximumFee;
      assert(remaining < required);
      log("restricted", {
        ...budget,
        refused,
        priceShock: prices,
        profitableDemand: 1100000,
        requiredFees: required,
        remaining,
        allowance: 0,
      });
      await ask("west", "service.cancel", { cycle: n });
      return send("wind", [t]);
    }
    if (g === 5) {
      const fallback =
        (await ask("sponsor", "gateway.discover", { cycle: n })) ||
        (await ask("north", "gateway.discover", { cycle: n }));
      if (!fallback) return false;
      const services = await offers(
        fallback.b.data.reviews.filter((i) => [7, 8, 9].includes(i)),
        n,
      );
      if (services.some((p) => p.i === 7) || services.length < 2) return false;
      const best = services[0];
      assert(s.cash >= budget.protected + best.price - s.fee && bal >= 80000);
      log("replacement", { ...budget, services, delta: best.price - s.fee });
      return send("replace", [t, best.i, best.price, hash([s.contract, best])]);
    }
    const directory =
      (await ask("coordinator", "gateway.discover", { cycle: n })) ||
      (await ask("west", "gateway.discover", { cycle: n }));
    if (!directory) return false;
    const catalog = directory.b.data;
    const machines = await offers(
      catalog.machines.filter((i) => [4, 5, 6].includes(i) && s.stock[i - 4] > 0),
      n,
    );
    const services = await offers(
      catalog.reviews.filter((i) => [7, 8, 9].includes(i)),
      n,
    );
    if (!machines.length || !services.length || (n <= 2 && services.length < 2)) return false;
    const a = machines[0],
      b = services[0],
      value = a.price + b.price;
    assert(s.cash >= budget.protected + value && bal >= 80000 && s.demand > value + 100000);
    log("authorized", { ...budget, machines, services, value });
    return send("accept", [t, a.i, b.i, a.price, b.price, hash([a, b]), c.batch]);
  }
  if (id >= 1 && id <= 3) {
    if (g === 1) {
      const bids = await offers([4, 5, 6], n);
      if (bids.length < 3) return false;
      const a = 36 + id * 2 + n,
        b = 15 + id,
        z = 20 + n;
      if (n === 2) log("new-demand", { work: [a, b, z], source: me, tick: t });
      return send("order", [t, id, a, b, z, 810000 + id * 10000]);
    }
    const proof = await ask(role(s.provider), "evidence.retrieve", { cycle: n });
    assert(hash(proof.b.data) === s.receipt);
    const layout = plan(...args(s)),
      actual = layout.time;
    assert(actual === s.result);
    put("export/consumed-" + n + ".json", { duty: duty(s), layout, saved: s.a + s.b + s.c - actual });
    return send("consume", [t, actual, s.receipt]);
  }
  if (id >= 4 && id <= 6) {
    assert(s.production === quote(id, n));
    if (g === 4) return send("cut", [t, s.contract]);
    const layout = plan(...args(s)),
      data = { ...duty(s), machine: id, result: layout.time, layout };
    const receipt = await ask(role(s.provider), "evidence.retain", data);
    assert(receipt?.b.data.digest === hash(data));
    return send("deliver", [t, layout.time]);
  }
  if (id === 18) {
    if (g === 8) {
      const x = await ask(role(s.provider), "agreement.recover", { cycle: n });
      assert(x && hash(x.b.data) === s.receipt && plan(...args(s)).time === s.result);
      log("resolved", { challenge: s.dissent, verified: s.result });
      return send("resolve", [t, s.receipt]);
    }
    const paid = await send("settle", [t], n === 1);
    if (n === 1) await send("settle", [t], false, false);
    return paid;
  }
  if (id === 17) {
    const choice = Math.max(s.a + s.b, s.c);
    return send("challenge", [t, n === 1 ? choice : plan(...args(s)).time]);
  }
  if (id === 13 && g === 1) {
    await send("review", [t, 4, s.result, s.receipt], false, false);
    put("obsolete.json", true);
    return true;
  }
  const body = await ask(role(s.provider), "evidence.retrieve", { cycle: n });
  const data = body.b.data;
  const [x, y, z] = args(s);
  const value = Math.min(Math.max(x, y + z), Math.max(y, x + z), Math.max(z, x + y));
  assert(data.result === value && data.contract === s.contract && s.result === value && s.fee === quote(s.provider, n));
  return send("review", [t, r, value, hash(data)], n === 1);
}
if (existsSync("pending.json")) {
  const { q } = get("pending.json");
  await send(q.op, q.args, q.lost);
}
if (me === "publisher" && !existsSync("issued.json")) {
  await send("form", [c.pin, c.charter, c.roles.map((role) => c.addresses[role])]);
  put("issued.json", true);
}
let prior = -1;
while (id >= 0 && Date.now() - anchor < 950000) {
  await wait(360 + Math.random() * 180);
  const a = await hint().catch(() => null);
  if (!a || prior === a.tick || !will(a)) continue;
  let s;
  try {
    s = await certified(a);
  } catch (e) {
    log("retry", String(e).slice(-380));
    continue;
  }
  if (will(s) && (await act(s)) !== false) prior = a.tick;
}
