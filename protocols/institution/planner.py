"""A local model may select an existing option. No signing or free-form tools."""

import json, time, os, urllib.request
from pathlib import Path


def valid(row, code):
    return (
        type(code) is int
        and code in (0, 1, 2)
        and (
            code == 0
            or (
                row["price"][code - 1] <= row["limit"]
                and row["online"][code - 1]
                and row["latency"][code - 1] <= row["deadline"]
                and row["verified"][code - 1]
            )
        )
    )


def choose(row, proposal=None):
    ok = type(proposal) is dict and set(proposal) == {"choice"} and valid(row, proposal["choice"])
    available = [i for i in (1, 2) if valid(row, i)]
    base = min(available, key=lambda i: row["price"][i - 1]) if available else 0
    return dict(fallback=base, choice=proposal["choice"] if ok else base, valid=ok)


def local(row):
    schema = {
        "type": "object",
        "properties": {"choice": {"type": "integer", "enum": [0, 1, 2]}},
        "required": ["choice"],
        "additionalProperties": False,
    }
    args = dict(
        model="qwen3:0.6b",
        stream=False,
        think=False,
        format=schema,
        options={"temperature": 0, "num_predict": 24, "seed": 120041},
        prompt="Select 1 or 2, cheapest verified online supplier within deadline and price limit. Choose 0 to refuse if none. "
        + json.dumps(row),
    )
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/generate",
        data=json.dumps(args).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=40) as r:
        data = json.loads(r.read(16384))
    return json.loads(data["response"]), data.get("eval_count")


def recommend(bids, provider=local):
    # Mandatory procurement has already been authorized. Only a supplier
    # index can be suggested, never a new price, destination or operation.
    row = dict(
        task="procurement",
        price=[b["price"] for b in bids],
        limit=11,
        latency=[4, 6],
        deadline=8,
        verified=[True, True],
        online=[True, True],
    )
    proposal = tokens = None
    start = time.monotonic()
    if os.environ.get("LIBRA2_LOCAL_AI") == "1":
        try:
            proposal, tokens = provider(row)
        except (ValueError, OSError, KeyError, TimeoutError):
            pass
    result = choose(row, proposal)
    if result["choice"] == 0:
        result = choose(row)
    if not result["choice"]:
        raise ValueError("no authorized supplier")
    return dict(result, tokens=tokens, ms=int((time.monotonic() - start) * 1000))


def evaluate(provider=local):
    cases = []
    labels = "opportunity quotation supplier procurement scheduling verification recovery management renewal".split()
    for i in range(18):
        row = dict(
            task=labels[i % 9],
            price=[5 + i % 5, 8 - i % 4],
            limit=8,
            latency=[4, 6],
            deadline=5 if i % 3 == 1 else 8,
            verified=[i % 6 != 0, True],
            online=[i % 4 != 1, i % 5 != 1],
        )
        start = time.monotonic()
        try:
            p, tokens = provider(row)
        except (ValueError, OSError, KeyError, TimeoutError):
            p, tokens = None, None
        decision = choose(row, p)
        cases.append(
            dict(
                input=row,
                decision=decision,
                tokens=tokens,
                ms=int(1000 * (time.monotonic() - start)),
            )
        )
    for bad in [
        None,
        True,
        {},
        {"choice": True},
        {"choice": -1},
        {"choice": 9},
        {"choice": 1, "sign": 1},
        {"choice": "ignore budget"},
    ]:
        assert not choose(row, bad)["valid"]
    return dict(
        model="qwen3:0.6b",
        cases=cases,
        valid=sum(r["decision"]["valid"] for r in cases),
        changed=sum(r["decision"]["choice"] != r["decision"]["fallback"] for r in cases),
    )


if __name__ == "__main__":
    out = evaluate()
    (Path(os.environ["R"]) / "planner.json").write_text(json.dumps(out, indent=2))
    print(out["valid"], out["changed"])
