"""Reproduce XII without touching it. Normalize the actual input to its cost branch."""

import json, os, sys, statistics, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "institution"))
from research import model, traces


def comparison(n=10000):
    differences, overhead, same = [], [], 0
    for case, rows in traces(120083, n):
        d = max(1, sum(r[0] for r in rows))
        a, b, c = [
            model(rows, case, k, 0, [], overhead=h) for k, h in [("D", 1), ("I", 1), ("I", 0)]
        ]
        differences.append((b[0] - a[0]) / d)
        overhead.append((b[5] - a[5]) / d)
        same += int(a == c)
    return dict(
        histories=n,
        delta=statistics.fmean(differences),
        assumption=statistics.fmean(overhead),
        identical=same,
        max_residual=max(abs(x + y) for x, y in zip(differences, overhead)),
    )


class MatchedCost(unittest.TestCase):
    def test_every_history(self):
        q = comparison()
        self.assertAlmostEqual(q["delta"], -1.3375364014473747)
        self.assertEqual(q["identical"], 10000)
        self.assertEqual(q["max_residual"], 0)


if __name__ == "__main__":
    report = comparison()
    print(report)
    (Path(os.environ["R"]) / "counterfactual.json").write_text(json.dumps(report, indent=2))
    unittest.main()
