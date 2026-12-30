// A separate native lab. No commercial choice can downgrade an existing obligation.
import { c, me, id, get, put, log, serve, hash, ask } from "./link.mjs";
import { hint, certified, send } from "./wallet.mjs";
import { cut, plan, check } from "../mesh/production.mjs";
import assert from "node:assert/strict";
import { randomInt } from "node:crypto";
import { setTimeout as wait } from "node:timers/promises";
const names = c.roles;
const buyer = (i) => 1 + (i % 3);
const provider = (i) => 4 + (i % 3);
const work = [{ length: 40, release: 0, work: [6, 7], grade: "A", due: 90 }];
function menu(i) {
  const { minimum, premium } = c.panel[i];
  const protection = ["direct", "central", "replicated", "individual", "aggregate"];
  return protection.map((route, tier) => ({
    i,
    route,
    tier,
    base: 340000,
    fee: 20000 + (tier >= 3 ? premium : 0),
    price: 360000 + (tier >= 3 ? premium : 0),
    lock: 240,
    terms: hash(work),
    seller: provider(i),
    pin: c.pin,
  }));
}
serve(({ from, method, data: { i, price, route } }) => {
  assert(i in c.panel);
  if (method === "menu") {
    assert(id === provider(i) && names[buyer(i)] === from);
    return menu(i);
  }
  if (method === "selected") {
    assert(id === provider(i) && names[buyer(i)] === from);
    const t = menu(i).find((x) => x.route === route && x.price === price);
    assert(t);
    put("bid" + i, t);
    return t;
  }
  if (method === "work") {
    assert([8, 9, buyer(i)].includes(names.indexOf(from)));
    return get("work" + i);
  }
  if (method === "route") {
    assert(from === names[11] && id === provider(i));
    return get("bid" + i);
  }
  throw Error();
});
async function request(n, method, data) {
  const a = await ask(names[n], method, data);
  assert(a);
  return a.b.data;
}
async function choose(i) {
  const offered = await request(provider(i), "menu", { i });
  assert(hash(offered) === hash(menu(i)));
  for (let j = offered.length - 1; j; j--) {
    const k = randomInt(j + 1);
    [offered[k], offered[j]] = [offered[j], offered[k]];
  }
  const policy = c.panel[i];
  // No unsupported premium for unobserved losses. Random presentation breaks ties.
  const best = offered
    .filter((x) => x.tier >= policy.minimum && x.price <= policy.cap)
    .sort((x, y) => x.price - y.price)[0];
  const t = best ? await request(provider(i), "selected", best) : null;
  assert(!best || hash(best) === hash(t));
  log("selection", { i, offered, policy, t });
  if (!t || t.tier < 3) return send("abstain", [i, 0]);
  return send("order", [i, 0, t.seller, 1, t.price, 0, hash(t)]);
}
function action(s) {
  const p = +s.period,
    rows = s.items.slice(0, p ? 3 : 9);
  if (id === 0) {
    if (!+s.frozen && rows.every((x) => +x.state >= 2)) return () => send("lock_window", [p]);
    if (+s.frozen && !+s.active) return () => send("advance", [p]);
  }
  for (const [j, r] of rows.entries()) {
    const i = p * 9 + j,
      state = +r.state;
    if (id === buyer(i) && !state) return () => choose(i);
    if (id === provider(i)) {
      if (state === 1)
        return () => {
          const offer = get("bid" + i);
          assert(hash(offer) === r.terms && offer.tier >= 3 && offer.price === r.price);
          return send("book", [i, r.rev, Math.floor(j / 3), r.terms]);
        };
      if (state === 2 && +s.frozen) return () => send("ready", [i, r.rev]);
      if (state === 4)
        return () => {
          const a = { i, parts: work, material: cut(work), schedule: plan(work) };
          put("work" + i, a);
          return send("deliver", [i, r.rev, hash(a), 40, a.schedule.score]);
        };
    }
    if ((id === 8 && state === 5) || (id === 9 && state === 6) || (id === buyer(i) && state === 8))
      return async () => {
        const x = await request(provider(i), "work", { i });
        assert(
          hash(x) === r.artifact &&
            hash(x.parts) === hash(work) &&
            check(work, x.material, x.schedule).makespan === r.score,
        );
        if (state === 8) {
          log("consumed", x);
          return send("consume", [i, 0, r.artifact]);
        }
        return send(state === 5 ? "review" : "inspect", [i, r.artifact, r.score]);
      };
  }
  if (id === 11 && rows.some((x) => +x.state === 9))
    return async () => {
      let mask = 0;
      for (const [j, r] of rows.entries()) {
        if (+r.state !== 9) continue;
        const i = p * 9 + j,
          t = await request(provider(i), "route", { i });
        assert(hash(t) === r.terms);
        if (t.route === "individual") return send("settle", [p, 1 << j]);
        mask |= 1 << j;
      }
      if (rows.every((x) => +x.state >= 9)) return send("settle", [p, mask]);
    };
}
if (me === "publisher") {
  await wait(1800);
  await send("form", [c.pin, c.charter, names.map((n) => c.addresses[n])]);
}
while (id >= 0 && id < 12) {
  await wait(360 + randomInt(120));
  const a = await hint().catch(() => null);
  if (!a) continue;
  if (+a.period >= 6) break;
  if (!action(a)) continue;
  let s;
  try {
    s = await certified(a);
  } catch {
    continue;
  }
  const run = action(s);
  if (run) await run();
}
