"""Genesis IX. Two-party synthetic material planning with one shared cutter."""

import hashlib
import json
from itertools import permutations, product

W, H = 12, 10
PROFILE = "libra2/090/pool"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(value):
    wire = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(wire.encode("ascii")).hexdigest()


def matrix(rows, n, low, high):
    require(
        type(rows) is list
        and low <= len(rows) <= high
        and all(
            type(row) is list
            and len(row) == n
            and all(type(v) is int and 0 <= v <= 65535 for v in row)
            for row in rows
        ),
        "integer matrix",
    )


def bounds(rows):
    matrix(rows, 7, 1, 2)
    require(
        len({r[0] for r in rows}) == len(rows) == len({r[1] for r in rows}),
        "duplicate claim",
    )
    for _, c, w, h, m, d, r in rows:
        require(
            c in (0, 1)
            and 0 < w <= W
            and 0 < h <= W
            and m < 16
            and 2 <= d <= 100
            and r in (0, 1)
            and (h <= H or (r and w <= H)),
            "demand limits",
        )


def orientations(row):
    w, h = row[2:4]
    if w <= W and h <= H:
        yield w, h
    if row[6] and w != h and h <= W and w <= H:
        yield h, w


def leftover(placements, count):
    """Coalesce horizontal free runs with identical spans on adjacent lines."""
    result = []
    for sheet in range(count):
        open_rows = {}
        for y in range(H):
            occupied = 0
            for _, _, s, x, base, w, h in placements:
                if s == sheet and base <= y < base + h:
                    occupied |= ((1 << w) - 1) << x
            current = {}
            x = 0
            while x < W:
                if (occupied >> x) & 1:
                    x += 1
                    continue
                left = x
                while x < W and not (occupied >> x) & 1:
                    x += 1
                if (left, x) in open_rows:
                    strip = open_rows[left, x]
                    strip[-1] += 1
                else:
                    strip = [sheet, left, y, x - left, 1]
                    result.append(strip)
                current[left, x] = strip
            open_rows = current
    return result


def plan(rows):
    """Enumerate orthogonal separations and cutter sequences for up to two components."""
    bounds(rows)
    best = None
    for seq in permutations(rows):
        for dims in product(*(orientations(r) for r in seq)):
            positions = [(0, 0, 0)]
            if len(seq) == 2:
                (w, h), (u, v) = dims
                positions = [(1, 0, 0)]
                if seq[0][4] == seq[1][4]:
                    if w + u <= W:
                        positions.append((0, w, 0))
                    if h + v <= H:
                        positions.append((0, 0, h))
            for slot, x, y in positions:
                time = 0
                ops = []
                placements = []
                for index, (row, (w, h)) in enumerate(zip(seq, dims)):
                    s, a, b = (slot, x, y) if index else (0, 0, 0)
                    time += int(index == 0 or s != 0)
                    placements.append([row[0], row[1], s, a, b, w, h])
                    ops.append([row[0], time, time + 1])
                    time += 1
                    if time > row[5]:
                        break
                else:
                    remnants = leftover(placements, slot + 1)
                    largest = max((r[3] * r[4] for r in remnants), default=0)
                    score = (slot + 1, time, -largest, len(remnants), ops, placements)
                    if best is None or score < best[0]:
                        best = (
                            score,
                            dict(
                                profile=PROFILE,
                                requirements=digest(rows),
                                sheets=slot + 1,
                                materials=[r[4] for r in seq[: slot + 1]],
                                placements=placements,
                                operations=ops,
                                remnants=remnants,
                            ),
                        )
    require(best is not None, "infeasible cutter deadlines")
    return best[1]


def verify(rows, artifact):
    """Validate independently by cell occupancy, material totals and machine timeline."""
    bounds(rows)
    require(
        type(artifact) is dict
        and set(artifact)
        == {
            "profile",
            "requirements",
            "sheets",
            "materials",
            "placements",
            "operations",
            "remnants",
        }
        and artifact["profile"] == PROFILE
        and artifact["requirements"] == digest(rows),
        "demand binding",
    )
    n = artifact["sheets"]
    materials = artifact["materials"]
    require(
        type(n) is int
        and 1 <= n <= len(rows)
        and type(materials) is list
        and len(materials) == n
        and all(type(m) is int and 0 <= m < 16 for m in materials),
        "sheet count",
    )
    parts, operations, remnants = (
        artifact[k] for k in ("placements", "operations", "remnants")
    )
    matrix(parts, 7, len(rows), len(rows))
    matrix(operations, 3, len(rows), len(rows))
    matrix(remnants, 5, 0, W * H * n)
    demand = {r[0]: r for r in rows}
    sheet_for = {}
    cells = [set() for _ in range(n)]

    def mark(s, x, y, w, h):
        require(s < n and w > 0 and h > 0 and x + w <= W and y + h <= H, "sheet bounds")
        patch = {(a, b) for a in range(x, x + w) for b in range(y, y + h)}
        require(cells[s].isdisjoint(patch), "overlapping stock")
        cells[s].update(patch)

    for i, c, s, x, y, w, h in parts:
        require(
            i in demand and i not in sheet_for and s < n, "duplicate or missing output"
        )
        _, owner, a, b, m, _, r = demand[i]
        require(
            owner == c
            and m == materials[s]
            and ((w, h) == (a, b) or (r and (w, h) == (b, a))),
            "ownership, material or rotation",
        )
        mark(s, x, y, w, h)
        sheet_for[i] = s
    require(all(cells), "unused sheet")
    used = sum(map(len, cells))
    for patch in remnants:
        mark(*patch)
    require(all(len(c) == W * H for c in cells), "unaccounted material")
    finish = 0
    seen = set()
    previous = None
    for i, start, end in operations:
        require(i in demand and i not in seen, "operation")
        require(
            start >= finish + int(previous != sheet_for[i])
            and end == start + 1
            and end <= demand[i][5],
            "equipment, setup or deadline",
        )
        previous = sheet_for[i]
        seen.add(i)
        finish = end
    return dict(valid=True, sheets=n, used=used, free=W * H * n - used, finish=finish)


def consume(rows, artifact, customer_int):
    """Load one assigned component into its owner's simulated assembly jig.

    The caller persists this pure receipt under a deployment-scoped demand key.
    No other customer's dimensions are returned to the consumer.
    """
    verify(rows, artifact)
    require(
        type(customer_int) is int and any(r[1] == customer_int for r in rows),
        "not an owner",
    )
    i, c, w, h, m, _, _ = next(r for r in rows if r[1] == customer_int)
    delivery = json.loads(json.dumps(artifact))
    _, _, s, x, y, a, b = next(p for p in delivery["placements"] if p[0] == i)
    finish = next(t[2] for t in delivery["operations"] if t[0] == i)
    jig = bytearray(w * h)
    for v in range(b):
        for u in range(a):
            px, py = (u, v) if (a, b) == (w, h) else (b - v - 1, u)
            position = py * w + px
            require(jig[position] == 0, "double loading")
            jig[position] = m + 1
    require(all(jig), "incomplete component")
    commitment = digest(delivery)
    return dict(
        demand=i,
        customer=c,
        material=m,
        area=len(jig),
        finish=finish,
        component=digest([PROFILE, commitment, i, c, s, x, y, w, h, jig.hex()]),
        artifact=commitment,
    )
