import assert from "node:assert/strict";
import { plan, cut, check } from "./production.mjs";
const part = (length) => ({ length, release: 0, due: 200, grade: "A", work: [4, 3] });
for (const n of [1, 2, 4, 8, 16]) {
  const p = Array.from({ length: n }, (_, i) => part(i % 2 ? 30 : 68)),
    m = cut(p),
    s = plan(p);
  const t = check(p, m, s);
  assert.equal(t.bars, Math.ceil(n / 2));
  assert.equal(t.pieces + t.kerf + t.offcut, 100 * t.bars);
  assert.equal(cut(p, false).bars.length, n);
  if (n <= 2) assert(t.makespan <= plan(p, 1).score);
  for (const mutate of [
    (m) => m.bars[0].left++,
    (m) => m.pieces[0].start++,
    (m) => m.pieces.push(m.pieces[0]),
    (m) => (m.pieces[0].kerf = 0),
    (m) => (m.bars[0].grade = "B"),
    (_, s) => (s.seq[0].start = -1),
    (_, s) => (s.seq[0].m = 2),
    (_, s) => s.seq[0].setup++,
    (_, s) => s.seq.pop(),
    (_, s) => s.score++,
    (_, s) => s.seq.reverse(),
  ]) {
    const [u, v] = structuredClone([m, s]);
    mutate(u, v);
    assert.throws(() => check(p, u, v));
  }
}
assert.throws(() => plan([{ ...part(50), due: 3 }]));
console.log("5 sizes, 55 corrupted witnesses and impossible deadline checked");
