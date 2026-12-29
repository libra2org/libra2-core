"""Surplus cutting, language extraction, independent checking, batch work and scheduling."""

import json, time, urllib.request, itertools, collections

NAMES = ["cut", "extract", "inspect", "batch", "schedule"]
MODELS = ["qwen3:0.6b", "gemma4:e2b"]


def check(ok):
    if not ok:
        raise ValueError("unacceptable work")


def pack(items, stock):
    """Minimize purchased bars by bounded exact search over offcuts + new stock."""
    check(
        0 < len(items) <= 8
        and len(stock) <= 10
        and all(type(i) == int and 0 < i <= 100 for i in items + stock)
    )
    left = list(stock)
    bins = [[] for _ in left]
    best = None

    def visit(rest):
        nonlocal best
        if best and len(left) >= len(best):
            return
        if not rest:
            best = [b[:] for b in bins]
            return
        size = rest[0]
        seen = set()
        for i, c in enumerate(left):
            if c < size or c in seen:
                continue
            seen.add(c)
            left[i] -= size
            bins[i].append(size)
            visit(rest[1:])
            bins[i].pop()
            left[i] += size
        left.append(100 - size)
        bins.append([size])
        visit(rest[1:])
        bins.pop()
        left.pop()

    visit(sorted(items, reverse=True))
    return best


def inspect(items, stock, bins):
    check(len(stock) <= len(bins) <= len(stock) + len(items))
    check(all(type(k) == int and 0 < k <= 100 for b in bins for k in b))
    check(collections.Counter(itertools.chain.from_iterable(bins)) == collections.Counter(items))
    for i, b in enumerate(bins):
        check(sum(b) <= (stock[i] if i < len(stock) else 100) and (b or i < len(stock)))
    return len(bins) - len(stock)


def infer(model, prompt, schema):
    check(model in MODELS and len(prompt) <= 1800)
    data = dict(
        model=model,
        prompt=prompt,
        format=schema,
        think=False,
        stream=False,
        options=dict(temperature=0, num_predict=160, num_ctx=2048),
    )
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with op.open("http://127.0.0.1:11434/api/generate", json.dumps(data).encode(), timeout=32) as f:
        r = json.loads(f.read(65536))
    check(r["done"] and r["model"] == model)
    return json.loads(r["response"]), r["eval_count"]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def work(skill, job, variant):
    a = time.monotonic_ns()
    tokens = 0
    if skill == "cut":
        result = pack(job["items"], job["stock"])
    elif skill == "inspect":
        result = inspect(job["items"], job["stock"], job["bins"])
    elif skill == "batch":
        lo, hi = job["interval"]
        check(0 <= lo < hi <= 1000000)
        result = sum((i * i) % 997 for i in range(lo, hi))
    elif skill == "schedule":
        times = job["durations"]
        check(1 <= len(times) <= 40)
        result = sorted(range(len(times)), key=times.__getitem__)
    elif skill == "extract":
        result, tokens = infer(
            MODELS[variant],
            "Extract ONLY the maximum permitted price as integer units. " + job["text"],
            dict(type="object", properties=dict(limit=dict(type="integer")), required=["limit"]),
        )
    else:
        raise ValueError("unknown skill")
    return dict(result=result, tokens=tokens, micros=(time.monotonic_ns() - a) // 1000)
