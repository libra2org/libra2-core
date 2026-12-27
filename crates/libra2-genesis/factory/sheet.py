"""Half-open integer envelopes. No cutting instructions or machine interfaces."""

import hashlib, json, time, math


def raw(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True).encode()


def digest(tag, obj):
    return hashlib.sha256(
        b"LIBRA2/030/" + tag.encode() + bytes([0]) + raw(obj)
    ).hexdigest()


def dims(p, r):
    i, w, h, m, rot = p
    return (h + 2 * m, w + 2 * m) if r else (w + 2 * m, h + 2 * m)


def inspect(task, plan):
    """Independent checker uses an occupancy bitset on every row."""
    w, h, parts = task
    if not (1 <= w <= 256 and 1 <= h <= 256 and 0 < len(plan) == len(parts) <= 48):
        return 0
    rows = {}
    used = set()
    for j, (p, x) in enumerate(zip(parts, plan)):
        i, a, b, m, rot = p
        pid, s, l, t, r = x
        if not all(type(k) == int and 0 <= k <= 65535 for k in [w, h, *p, *x]):
            return 0
        if (
            i != j
            or pid != i
            or min(a, b) == 0
            or m > 16
            or not r <= rot <= 1
            or s >= len(plan)
        ):
            return 0
        u, v = dims(p, r)
        if l + u > w or t + v > h:
            return 0
        mask = ((1 << u) - 1) << l
        for y in range(t, t + v):
            key = (s, y)
            old = rows.get(key, 0)
            if old & mask:
                return 0
            rows[key] = old | mask
        used.add(s)
    return len(used) if used == set(range(len(used))) else 0


def shelf(task):
    w, h, parts = task
    shelves = []
    out = []
    for p in sorted(parts, key=lambda p: -dims(p, 0)[1]):
        r = int((dims(p, 0)[0] > w or dims(p, 0)[1] > h) and p[4])
        a, b = dims(p, r)
        if a > w or b > h:
            return []
        for s, levels in enumerate(shelves + [[]]):
            if not levels:
                shelves.append(levels)
            for row in levels:
                if row[0] + a <= w and row[2] >= b:
                    break
            else:
                y = sum(row[2] for row in levels)
                if y + b > h:
                    continue
                row = [0, y, b]
                levels.append(row)
            out.append([p[0], s, row[0], row[1], r])
            row[0] += a
            break
    return sorted(out)


def skyline(task, variant=0):
    w, h, parts = task
    heights = []
    out = []
    order = sorted(parts, key=lambda p: -(p[1] * p[2] if variant else p[2]))
    for p in order:
        for s, ys in enumerate(heights + [[0] * w]):
            best = None
            for r in range(p[4] + 1):
                a, b = dims(p, r)
                for x in range(w - a + 1):
                    y = max(ys[x : x + a])
                    if y + b <= h:
                        candidate = (y + b if variant else y, x, r, y, a, b)
                        if best is None or candidate < best:
                            best = candidate
            if best:
                _, x, r, y, a, b = best
                if s == len(heights):
                    heights.append(ys)
                ys[x : x + a] = [y + b] * a
                out.append([p[0], s, x, y, r])
                break
        else:
            return []
    return sorted(out)


def free_rectangles(task, variant=0):
    w, h, parts = task
    slots = []
    out = []
    for p in sorted(parts, key=lambda p: -(max(p[1:3]) if variant else p[1] * p[2])):
        best = None
        for s, x, y, u, v in slots + [(len(out), 0, 0, w, h)]:
            for r in range(p[4] + 1):
                a, b = dims(p, r)
                if x + a <= u and y + b <= v:
                    score = (
                        int(s == len(out)),
                        min(u - x - a, v - y - b),
                        y,
                        x,
                        s,
                        r,
                        a,
                        b,
                    )
                    if best is None or score < best:
                        best = score
        if not best:
            return []
        fresh, _, y, x, s, r, a, b = best
        if fresh:
            s = len(set(o[1] for o in out))
            slots.append((s, 0, 0, w, h))
        out.append([p[0], s, x, y, r])
        new = []
        for j, l, t, u, v in slots:
            if j != s or l >= x + a or t >= y + b or u <= x or v <= y:
                new.append((j, l, t, u, v))
                continue
            if l < x:
                new.append((j, l, t, x, v))
            if t < y:
                new.append((j, l, t, u, y))
            if x + a < u:
                new.append((j, x + a, t, u, v))
            if y + b < v:
                new.append((j, l, y + b, u, v))
        slots = list(dict.fromkeys(new))[:256]
    return sorted(out)


def solve(task, method):
    return (skyline, free_rectangles)[method % 2](task, method // 2)


def family(task):
    w, h, p = task
    area = sum(math.prod(dims(x, 0)) for x in p)
    return ("tight" if area % (w * h) > w * h * 0.72 else "mixed") + str(len(p) // 20)


def lower(task):
    w, h, p = task
    return math.ceil(sum(math.prod(dims(x, 0)) for x in p) / (w * h))


FIXTURE = [10, 10, [[0, 6, 6, 0, 0], [1, 4, 5, 0, 0], [2, 4, 5, 0, 0], [3, 6, 4, 0, 0]]]
OFFER = [[0, 0, 0, 0, 0], [1, 0, 6, 0, 0], [2, 0, 6, 5, 0], [3, 0, 0, 6, 0]]
