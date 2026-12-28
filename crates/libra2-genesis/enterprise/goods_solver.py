"""Strong in-process control. Enumerate slicing trees over all part subsets."""

from goods import WIDTH, HEIGHT, _plan, layout, optimize, schedule


def _splits(mask):
    # Enumerate unordered proper bipartitions by keeping the anchor in the right side.
    rest = mask ^ (mask & -mask)
    left = rest
    while left:
        yield left, mask ^ left
        left = (left - 1) & rest


def _slicing(req):
    """Find the fewest sheets among recursive horizontal and vertical cuts."""
    n = len(req["parts"])
    whole = (1 << n) - 1
    trees, sheets = {}, {0: ()}
    for mask in range(1, whole + 1):
        options = {}
        if not mask & (mask - 1):
            i = mask.bit_length() - 1
            a, b = req["parts"][i]
            for w, h in ((a, b), (b, a)):
                if w <= WIDTH and h <= HEIGHT:
                    options[w, h] = (i, w, h)
        else:
            for left, right in _splits(mask):
                for (w, h), a in trees[left].items():
                    for (u, v), b in trees[right].items():
                        if w + u <= WIDTH:
                            options[w + u, max(h, v)] = (a, b, w, 0)
                        if h + v <= HEIGHT:
                            options[max(w, u), h + v] = (a, b, 0, h)
        # For every width retain only strictly improving heights. Smaller boxes
        # can replace larger ones in any parent while preserving feasibility.
        frontier = {}
        best_height = HEIGHT + 1
        for w, h in sorted(options):
            if h < best_height:
                frontier[w, h] = options[w, h]
                best_height = h
        trees[mask] = frontier
        if frontier:
            sheets[mask] = (mask,)
        else:
            sheets[mask] = min(
                (sheets[a] + sheets[b] for a, b in _splits(mask)), key=len
            )

    rows = []

    def emit(node, s, x, y):
        if len(node) == 3:
            i, w, h = node
            rows.append([i, s, x, y, w, h])
        else:
            a, b, dx, dy = node
            emit(a, s, x, y)
            emit(b, s, x + dx, y + dy)

    for s, mask in enumerate(sheets[whole]):
        emit(next(iter(trees[mask].values())), s, 0, 0)
    return _plan(req, rows)


def direct(req):
    # The customer can also run the enterprise heuristic. A tight area
    # bound avoids dynamic programming on instances already solved optimally.
    fast = optimize(req, layout(req))
    area = sum(w * h for w, h in req["parts"])
    if area <= WIDTH * HEIGHT * (fast["sheets"] - 1):
        alternative = _slicing(req)
        if alternative["sheets"] < fast["sheets"]:
            fast = alternative
    return schedule(req, fast)
