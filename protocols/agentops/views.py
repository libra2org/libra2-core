"""Read-only views over audited deployments."""

from audit16 import *


def measures(results):
    def comparison(metric, reduce):
        a, b = (
            [order[metric] for exp in subset for order in exp["orders"]]
            for subset in [results[:1], results[1:]]
        )
        x, y = reduce(a), reduce(b)
        return dict(
            separate=x,
            combined=y,
            savingPercent=round(100 - 100 * y / x, 3),
            count=[len(a), len(b)],
        )

    return dict(medianGas=comparison("gas", median), p95Ms=comparison("latency", p95))


def display(key):
    results = [load(d / "audit.json") for d in runs()]
    if key == "performance":
        return measures(results)
    if key == "break-even":
        return load(R / "economics.json")["evaluation"]["contrasts"]
    fields = dict(
        operators="resources margin",
        remote="wire dialogs",
        wallet="balances revenue cash claim frozen",
        gas="gas fees burn",
        renewal="orders",
        verification="aborts orders",
        consensus="partition epochs",
    )
    if key == "operator-loss":
        return [load(d / "events.json") for d in runs()]
    return [{k: r[k] for k in fields[key].split()} for r in results]


if __name__ == "__main__":
    print(json.dumps(display(sys.argv[1]), indent=2))
