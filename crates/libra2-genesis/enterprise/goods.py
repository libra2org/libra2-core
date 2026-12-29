"""Version 80. Discrete sheet planning for the synthetic factory, no machine I/O."""

import hashlib
import json

VERSION = "libra2/080/sheet"
WIDTH, HEIGHT = 12, 10


def _require(ok, label):
    if not ok:
        raise ValueError(label)


def _plain(x):
    if type(x) is dict:
        return all(type(k) is str and _plain(v) for k, v in x.items())
    if type(x) is list:
        return all(_plain(v) for v in x)
    return type(x) in (str, int, bool, type(None))


def digest(x):
    _require(_plain(x), "JSON values only, no floating point")
    raw = json.dumps(x, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def request(order):
    """Deterministic demand book. Dimensions include a simulated tool allowance."""
    _require(type(order) is int and 0 <= order < 64, "order")
    noise = hashlib.sha256(f"{VERSION}/{order}".encode()).digest()
    a, b = 4 + noise[0] % 5, 3 + noise[1] % 4
    kind = order % 4
    if kind == 0:
        parts = [[4, 3], [3, 3], [2, 3 + noise[1] % 3]]
    elif kind == 1:
        # A tiled blank whose two columns have different cross cuts.
        parts = [[a, b], [12 - a, 7], [a, 10 - b], [12 - a, 3]]
    else:
        parts = [
            [2 + noise[2 * i] % 6, 2 + noise[2 * i + 1] % 5] for i in range(5 + kind)
        ]
    return dict(
        version=VERSION,
        order=order,
        stock=[WIDTH, HEIGHT],
        parts=parts,
        rotation=True,
        deadline=22 + 4 * len(parts),
        units="grid cells",
    )


def _request(req):
    _require(
        type(req) is dict and digest(req) == digest(request(req.get("order"))),
        "unknown or altered specification",
    )


def _plan(req, placements):
    return dict(
        version=VERSION,
        order=req["order"],
        request_hash=digest(req),
        placements=sorted(placements),
        sheets=max(row[1] for row in placements) + 1,
    )


def layout(req):
    """Input-order shelf baseline. Coordinates start at the lower left of each sheet."""
    _request(req)
    shelf = x = y = sheet = 0
    rows = []
    for i, (w, h) in enumerate(req["parts"]):
        if x + w > WIDTH:
            x, y, shelf = 0, y + shelf, 0
        if y + h > HEIGHT:
            x, y, sheet, shelf = 0, 0, sheet + 1, 0
        rows.append([i, sheet, x, y, w, h])
        x += w
        shelf = max(shelf, h)
    return _plan(req, rows)


def _check_plan(req, plan):
    """Independent geometric acceptance by cell occupancy, not packing heuristics."""
    _request(req)
    _require(
        type(plan) is dict
        and set(plan) == {"version", "order", "request_hash", "placements", "sheets"},
        "layout shape",
    )
    n = len(req["parts"])
    _require(
        plan["version"] == VERSION
        and type(plan["order"]) is int
        and plan["order"] == req["order"]
        and plan["request_hash"] == digest(req)
        and type(plan["sheets"]) is int
        and 1 <= plan["sheets"] <= n,
        "layout binding",
    )
    rows = plan["placements"]
    _require(type(rows) is list and len(rows) == n, "bill of materials")
    used = [set() for _ in range(plan["sheets"])]
    for i, row in enumerate(rows):
        _require(
            type(row) is list and len(row) == 6 and all(type(v) is int for v in row),
            "placement shape",
        )
        part, s, x, y, w, h = row
        _require(
            part == i and [w, h] in (req["parts"][i], req["parts"][i][::-1]),
            "part substitution",
        )
        _require(
            0 <= s < len(used) and 0 <= x <= WIDTH - w and 0 <= y <= HEIGHT - h,
            "stock bounds",
        )
        cells = {(a, b) for a in range(x, x + w) for b in range(y, y + h)}
        _require(used[s].isdisjoint(cells), "overlap")
        used[s].update(cells)
    _require(all(used), "unused sheet")
    return [len(v) for v in used]


def _fit(req, sequence, vertical):
    sheets = []
    rows = []
    for i in sequence:
        a, b = req["parts"][i]
        for s in range(len(sheets) + 1):
            if s == len(sheets):
                sheets.append([])
            boxes = sheets[s]
            best = None
            for w, h in sorted({(a, b), (b, a)}):
                for x in {0} | {r for _, _, r, _ in boxes}:
                    if x + w > WIDTH:
                        continue
                    for y in {0} | {t for _, _, _, t in boxes}:
                        if y + h > HEIGHT:
                            continue
                        if any(
                            x < r and l < x + w and y < t and bottom < y + h
                            for l, bottom, r, t in boxes
                        ):
                            continue
                        score = (x + w, y + h) if vertical else (y + h, x + w)
                        candidate = (score, x, y, w, h)
                        if best is None or candidate < best:
                            best = candidate
            if best is not None:
                _, x, y, w, h = best
                boxes.append((x, y, x + w, y + h))
                rows.append([i, s, x, y, w, h])
                break
    return _plan(req, rows)


def optimize(req, candidate):
    """Compete the supplied layout against eight edge-packing variants."""
    _check_plan(req, candidate)
    parts = req["parts"]
    best = candidate
    lower = (sum(a * b for a, b in parts) + WIDTH * HEIGHT - 1) // (WIDTH * HEIGHT)
    for metric in (lambda a, b: a * b, max, lambda a, b: a, lambda a, b: b):
        seq = sorted(range(len(parts)), key=lambda i: -metric(*parts[i]))
        for vertical in (False, True):
            if best["sheets"] == lower:
                return best
            other = _fit(req, seq, vertical)
            if other["sheets"] < best["sheets"]:
                best = other
    return best


def _manifest(areas):
    return [[s, used, WIDTH * HEIGHT - used] for s, used in enumerate(areas)]


def schedule(req, optimized):
    """One cutter, then one of two independent quality benches."""
    areas = _check_plan(req, optimized)
    operations = []
    cutter, benches = 0, [0, 0]
    for part, sheet, _, _, w, h in sorted(
        optimized["placements"], key=lambda row: row[1]
    ):
        done = cutter + (2 * (w + h) + 7) // 8
        lane = min(range(2), key=benches.__getitem__)
        start = max(done, benches[lane])
        benches[lane] = start + 5
        operations.append([part, sheet, cutter, done, lane, start, start + 5])
        cutter = done
    return dict(
        version=VERSION,
        order=req["order"],
        request_hash=digest(req),
        plan=optimized,
        manifest=_manifest(areas),
        operations=operations,
        makespan=max(benches),
    )


def verify(req, scheduled):
    """Audit the submitted artifact by constraints, without invoking a solver."""
    _require(
        type(scheduled) is dict
        and set(scheduled)
        == {
            "version",
            "order",
            "request_hash",
            "plan",
            "manifest",
            "operations",
            "makespan",
        },
        "schedule shape",
    )
    areas = _check_plan(req, scheduled["plan"])
    _require(
        scheduled["version"] == VERSION
        and type(scheduled["order"]) is int
        and scheduled["order"] == req["order"]
        and scheduled["request_hash"] == digest(req),
        "delivery binding",
    )
    _require(
        digest(scheduled["manifest"]) == digest(_manifest(areas)), "stock mismatch"
    )
    ops = scheduled["operations"]
    _require(type(ops) is list and len(ops) == len(req["parts"]), "work count")
    calendars = [[], [], []]
    parts = set()
    for op in ops:
        _require(
            type(op) is list and len(op) == 7 and all(type(v) is int for v in op),
            "operation format",
        )
        i, s, start, cut, bench, test, end = op
        _require(0 <= i < len(ops) and i not in parts and bench in (0, 1), "resource")
        parts.add(i)
        row = scheduled["plan"]["placements"][i]
        _require(
            s == row[1]
            and 0 <= start < cut <= test < end <= 256
            and cut - start == (sum(row[4:]) + 3) // 4
            and end - test == 5,
            "dependency or duration",
        )
        calendars[0].append((start, cut))
        calendars[bench + 1].append((test, end))
    for lane in calendars:
        lane.sort()
        _require(all(a[1] <= b[0] for a, b in zip(lane, lane[1:])), "capacity")
    finish = max(row[6] for row in ops)
    _require(
        type(scheduled["makespan"]) is int and scheduled["makespan"] == finish,
        "false completion time",
    )
    return dict(
        valid=True,
        order=req["order"],
        artifact_hash=digest(scheduled),
        sheets=len(areas),
        makespan=finish,
        on_time=finish <= req["deadline"],
        waste=len(areas) * WIDTH * HEIGHT - sum(areas),
    )


def consume(req, scheduled):
    """Deserialize and run the verified job in a fresh, entirely virtual factory."""
    receipt = verify(req, scheduled)
    _require(receipt["on_time"], "late job")
    job = json.loads(json.dumps(scheduled))
    stock = [bytearray([1] * (WIDTH * HEIGHT)) for _ in job["manifest"]]
    ready = {}
    for i, sheet, _, _, _, _, end in sorted(job["operations"], key=lambda row: row[2]):
        _, _, x, y, w, h = job["plan"]["placements"][i]
        for line in range(y, y + h):
            pos = line * WIDTH + x
            _require(sum(stock[sheet][pos : pos + w]) == w, "material consumed")
            stock[sheet][pos : pos + w] = bytes(w)
        ready[i] = [i, *req["parts"][i], end]
    kit = [ready[i] for i in range(len(req["parts"]))]
    waste = sum(map(sum, stock))
    _require(waste == receipt["waste"], "consumer stock discrepancy")
    return dict(
        order=req["order"],
        accepted=True,
        artifact_hash=receipt["artifact_hash"],
        stock_used=len(stock),
        assembled=len(kit),
        waste=waste,
        kit_hash=digest([receipt["artifact_hash"], kit]),
    )
