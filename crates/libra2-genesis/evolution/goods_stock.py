"""Append-only, independently replayable material journal for the IX resource control.

The journal identifies a physical sheet by lot, then a remnant by the digest of
its parent, the consuming commitment and rectangle. Each spent rectangle is
partitioned exactly once, atomically with the creation of all children.
"""

import json
import sqlite3

from goods import W, H, require, verify, consume, digest


def state(events):
    free = {}
    held = {}
    claims = {}
    history = {}
    output = {}
    lots = set()
    for event in events:
        op = event[0]
        if op == "stock":
            _, lot, material = event
            require(
                type(lot) is str
                and lot.isalnum()
                and lot not in lots
                and type(material) is int
                and 0 <= material < 16,
                "duplicate or invalid lot",
            )
            lots.add(lot)
            free[lot] = [lot, material, 0, 0, W, H]
        elif op == "reserve":
            _, name, token, rows, artifact, owners = event
            require(token in free and name not in history, "unavailable material")
            check = verify(rows, artifact)
            require(
                check["sheets"] == 1 and sorted(r[1] for r in rows) == owners,
                "missing consent or multi-sheet scope",
            )
            rect = free.pop(token)
            lot, material, x, y, w, h = rect
            for i, c, s, a, b, u, v in artifact["placements"]:
                require(
                    i not in claims
                    and a + u <= w
                    and b + v <= h
                    and artifact["materials"][0] == material,
                    "material mismatch, overcut or duplicate claim",
                )
                claims[i] = name
            held[name] = rect
            history[name] = dict(
                phase="reserved", token=token, rows=rows, artifact=artifact
            )
        elif op in ("start", "cut", "cancel"):
            _, name = event
            require(name in held, "no material")
            job = history[name]
            require(
                job["phase"] == ("started" if op == "cut" else "reserved"), "permit"
            )
            if op == "start":
                job["phase"] = "started"
                continue
            rect = held.pop(name)
            if op == "cancel":
                free[job["token"]] = rect
                for row in job["rows"]:
                    del claims[row[0]]
                job["phase"] = "cancelled"
                continue
            # Only this event spends the input lot. Nothing after it can uncut it.
            lot, material, x, y, w, h = rect
            job["phase"] = "cut"
            for i, c, _, a, b, u, v in job["artifact"]["placements"]:
                output[i] = dict(
                    owner=c,
                    source=[lot, material, x + a, y + b, u, v],
                    phase="finished",
                    receipt=None,
                )
            for _, a, b, u, v in job["artifact"]["remnants"]:
                # Crop the template's unused area to the actual input remnant.
                if a < w and b < h:
                    child = [lot, material, x + a, y + b, min(w - a, u), min(h - b, v)]
                    key = digest([job["token"], name, child])
                    require(key not in free, "duplicate remnant")
                    free[key] = child
        elif op in ("accept", "dispute", "settle"):
            _, i, customer, value = event
            require(i in output and output[i]["owner"] == customer, "ownership")
            part = output[i]
            job = history[claims[i]]
            if op == "dispute":
                require(part["phase"] == "finished" and value is None, "stale dispute")
                part["phase"] = "disputed"
            elif op == "accept":
                require(
                    part["phase"] in ("finished", "disputed")
                    and digest(consume(job["rows"], job["artifact"], customer))
                    == digest(value),
                    "stale or invalid receipt",
                )
                part.update(phase="accepted", receipt=value)
            else:
                require(
                    part["phase"] == "accepted"
                    and digest(part["receipt"]) == digest(value),
                    "payment eligibility",
                )
                part["phase"] = "settled"
        else:
            raise ValueError("unknown event")
        # A second, cell-wise check covers every historical lot at each mutation.
        seen = set()
        for lot, material, x, y, w, h in [
            *free.values(),
            *held.values(),
            *(p["source"] for p in output.values()),
        ]:
            cells = {(lot, a, b) for a in range(x, x + w) for b in range(y, y + h)}
            require(
                lot in lots
                and w > 0
                and h > 0
                and 0 <= x <= W - w
                and 0 <= y <= H - h
                and not seen.intersection(cells),
                "overlap",
            )
            seen.update(cells)
        require(len(seen) == len(lots) * W * H, "unaccounted stock")
    return dict(
        sheets=len(lots),
        free=free,
        held=held,
        parts={str(k): v for k, v in output.items()},
        commitments={k: v["phase"] for k, v in history.items()},
    )


class Inventory:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=5)
        self.db.execute("pragma synchronous=full")
        self.db.execute(
            "create table if not exists cuts (n integer primary key, event text not null, head text not null)"
        )

    def events(self):
        log = []
        last = "origin"
        for n, raw, head in self.db.execute("select n,event,head from cuts order by n"):
            event = json.loads(raw)
            require(
                n == len(log) + 1 and head == digest([last, n, event]),
                "damaged journal",
            )
            last = head
            log.append(event)
        return log, last

    def append(self, *event):
        with self.db:
            self.db.execute("begin immediate")
            log, last = self.events()
            n = len(log) + 1
            check = state(log + [list(event)])
            self.db.execute(
                "insert into cuts values(?,?,?)",
                (n, json.dumps(event), digest([last, n, event])),
            )
        return check

    def close(self):
        self.db.close()
