// Bounded strip cutting followed by two non-preemptive operations per part.
// One length unit of kerf per cut. All work is digital.
import assert from "node:assert/strict";
export function cut(parts, shared = true) {
  const bars = [],
    pieces = [];
  for (const [i, p] of parts.entries()) {
    const compatible = (b) => b.grade === p.grade && b.left >= p.length + 1;
    let bar = shared ? bars.find(compatible) : null;
    if (!bar) {
      bar = { bar: bars.length, grade: p.grade, left: 100 };
      bars.push(bar);
    }
    pieces.push({ i, bar: bar.bar, start: 100 - bar.left, length: p.length, kerf: 1 });
    bar.left -= p.length + 1;
  }
  return { pieces, bars };
}
export const down = [
  [[12, 17]],
  [
    [0, 3],
    [27, 31],
  ],
  [
    [9, 13],
    [40, 44],
  ],
];
function interval(t, d, m) {
  for (const [a, b] of down[m]) if (t < b && t + d > a) t = b;
  return t;
}
export function plan(parts, rule = 0) {
  const n = parts.length;
  const eligible = (i, j) => (j === 0 ? [0, 1] : [1, 2]);
  let best;
  function visit(q, clocks, grade, seq, done) {
    if (seq.length === 2 * n) {
      let score = Math.max(...clocks);
      if (!best || score < best.score) best = { score, seq };
      return;
    }
    const moves = [];
    for (let i = 0; i < n; i++) {
      const j = q[i];
      if (j === 2) continue;
      for (const m of eligible(i, j)) {
        const p = parts[i],
          setup = grade[m] && grade[m] !== p.grade ? 2 : 0;
        const d = p.work[j] + setup + (m === 1 ? 1 : 0);
        const start = interval(Math.max(done[i], clocks[m]), d, m),
          end = start + d;
        if (end > p.due || (best && end >= best.score)) continue;
        moves.push({ i, j, m, start, end, setup });
      }
    }
    moves.sort((a, b) => (rule === 1 ? b.i - a.i || a.end - b.end : a.end - b.end || a.i - b.i));
    for (const x of moves) {
      const { i, m, end } = x;
      let Q = q.slice(),
        C = clocks.slice(),
        G = grade.slice(),
        D = done.slice();
      Q[i]++;
      C[m] = end;
      G[m] = parts[i].grade;
      D[i] = end;
      visit(Q, C, G, seq.concat(x), D);
      if (n > 2 || rule === 1) break;
    }
  }
  visit(
    Array(n).fill(0),
    [0, 0, 0],
    [null, null, null],
    [],
    parts.map((x) => x.release),
  );
  assert(best, "infeasible schedule");
  return best;
}
// Check the actual witness, independently of the search and allocation rules.
export function check(parts, material, schedule) {
  const stock = material.bars.map(() => 100),
    seen = new Set();
  assert(parts.length > 0 && parts.length <= 16 && material.bars.length <= Math.ceil(parts.length / 2));
  for (const x of material.pieces) {
    const p = parts[x.i],
      b = material.bars[x.bar];
    assert(!seen.has(x.i) && b.bar === x.bar && p.grade === b.grade && p.length === x.length);
    assert(x.kerf === 1 && x.start === 100 - stock[x.bar]);
    stock[x.bar] -= x.length + 1;
    assert(stock[x.bar] >= 0);
    seen.add(x.i);
  }
  assert(seen.size === parts.length && stock.every((v, i) => v === material.bars[i].left));
  let last = parts.map((p) => p.release),
    step = parts.map(() => 0),
    busy = [0, 0, 0],
    setup = [null, null, null];
  for (const x of schedule.seq) {
    const { i, j, m, start, end } = x,
      p = parts[i];
    assert(Number.isSafeInteger(start) && j === step[i]++ && [0, 1].includes(j) && [j, j + 1].includes(m));
    assert(start >= busy[m] && start >= last[i] && end <= p.due && down[m].every(([a, b]) => end <= a || start >= b));
    const change = setup[m] !== null && setup[m] !== p.grade ? 2 : 0;
    assert(x.setup === change && end - start === change + p.work[j] + (m === 1 ? 1 : 0));
    last[i] = busy[m] = end;
    setup[m] = p.grade;
  }
  assert(step.every((x) => x === 2) && schedule.score === Math.max(...busy));
  return {
    bars: stock.length,
    offcut: stock.reduce((a, b) => a + b, 0),
    kerf: parts.length,
    pieces: parts.reduce((a, p) => a + p.length, 0),
    makespan: schedule.score,
    lower: Math.max(
      ...parts.map((p) => p.release + p.work[0] + p.work[1]),
      Math.ceil(parts.reduce((a, p) => a + p.work[0] + p.work[1], 0) / 3),
    ),
  };
}
