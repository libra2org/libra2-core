// The REST view routes work only. Decisions require a pinned committee proof.
import { c, me, id, get, put, log } from "./link.mjs";
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { existsSync, renameSync } from "node:fs";
import { setTimeout as wait } from "node:timers/promises";
export const rpc = async (path) => {
  const x = await fetch("http://" + c.api + "/v1" + path, { redirect: "error", signal: AbortSignal.timeout(4500) });
  if (!x.ok) throw Error(path + " " + (await x.text()).slice(0, 190));
  return x.json();
};
function run([file, ...args], input) {
  return new Promise((resolve, reject) => {
    const p = execFile(file, args, { timeout: 160000 }, (e, o, err) =>
      e ? reject(Error(String(e) + " " + err.slice(-500))) : resolve(o.trim()),
    );
    p.stdin.on("error", () => {});
    p.stdin.end(JSON.stringify(input));
  });
}
export function decode(hex) {
  const b = Buffer.from(hex, "hex");
  let pos = 0;
  function take(n) {
    pos += n;
    assert(pos <= b.length);
    return b.subarray(pos - n, pos).toString("hex");
  }
  const blob = () => take(b[pos++]),
    num = () => Number(Buffer.from(take(8), "hex").readBigUInt64LE()),
    addr = () => "0x" + take(32);
  assert(blob() === c.pin && blob() === c.charter && b[pos++] === c.roles.length);
  for (const k of c.roles) assert(addr() === c.addresses[k]);
  const s = { writer: addr() };
  for (const k of c.fields) s[k] = num();
  s.stock = Array.from({ length: b[pos++] }, num);
  s.busy = Array.from({ length: b[pos++] }, num);
  s.items = Array.from({ length: b[pos++] }, () => ({
    ...Object.fromEntries(c.right.map((k) => [k, num()])),
    terms: blob(),
    artifact: blob(),
  }));
  assert(
    pos === b.length &&
      s.items.length === 9 &&
      s.cash >= 3200000 &&
      s.claim === 240000 &&
      s.pieces + s.bars <= s.bars * 100,
  );
  return s;
}
export async function proof(h) {
  assert(/^0x[0-9a-f]{64}$/.test(h));
  const p = h + ".bcs";
  const v = JSON.parse(
    await run(
      [
        process.env.BIN + "/agent-wallet",
        existsSync(p) ? "market-replay" : "market-proof",
        process.cwd(),
        c.pin,
        c.waypoint,
        h,
        process.cwd() + "/" + p,
      ],
      {},
    ),
  );
  assert(v.tx_hash === h && v.native_pin === c.pin && v.module.replace(/^0x/, "") === c.target.slice(2));
  if (v.success) {
    v.state = decode(v.market);
    assert(v.state.writer === "0x" + v.payer);
  }
  delete v.market;
  return v;
}
export const hint = () =>
  rpc("/accounts/" + c.addresses.publisher + "/resource/" + c.target + "::Market").then((r) => r.data);
export async function certified(a) {
  a.writer = "0x" + a.writer.slice(2).padStart(64, "0");
  assert(Object.values(c.addresses).includes(a.writer));
  let end = Number((await rpc("")).ledger_version),
    last;
  for (let i = 0; i < 25 && end >= 0 && !last; i++) {
    const start = Math.max(0, end - 99);
    const txs = await rpc("/transactions?start=" + start + "&limit=100");
    last = txs
      .reverse()
      .find(
        (t) =>
          t.success && t.sender && BigInt(t.sender) === BigInt(a.writer) && t.payload.function?.includes("::lot::"),
      );
    end = start - 1;
  }
  const v = await proof(last.hash);
  assert(String(v.state.tick) === a.tick && v.state.writer === a.writer);
  const p = "watermark.json";
  assert(!existsSync(p) || get(p) <= v.version);
  put(p, v.version);
  log("certified", { hash: last.hash, version: v.version, tick: v.state.tick });
  return v.state;
}
export async function send(op, args, lost = false, expect = true) {
  const q = { pin: c.pin, op, args, lost };
  const start = Date.now();
  log("intent", q);
  const h = await run(c.sdk, q);
  const broadcast = Date.now();
  let v;
  for (let i = 0; i < 14; i++) {
    try {
      v = await proof(h);
      break;
    } catch (e) {
      if (i === 13) throw e;
      await wait(280);
    }
  }
  if (v.success !== expect) log("unexpected", v.execution);
  assert(v.function === op && "0x" + v.payer === c.addresses[me] && v.success === expect);
  renameSync("pending.json", "closed-" + h + ".json");
  log("confirmed", {
    h,
    op,
    success: v.success,
    version: v.version,
    gas: v.gas,
    broadcast: broadcast - start,
    proof: Date.now() - broadcast,
    elapsed: Date.now() - start,
    lost,
  });
  return v;
}
