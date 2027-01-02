"""Carry all 129 prior rows unchanged. ``python crosswalk25.py <xxiv acceptance> <xxiv crosswalk> <out.json>``"""
import hashlib, json, sys

# Which XXV claim adds evidence to a v0.24.0 claim. A missing entry means: kept as recorded, not tested again.
AGAIN = dict(L01=["M01"], L02=["M07"], L04=["M09"], L05=["M08"], L06=["M04"], L07=["M07"], L08=["M07"], L09=["M01"], L11=["M05"], L12=["M12"], L13=["M10", "M16"], L15=["M15"], L16=["M17"], L17=["M18"], L19=["M19"], L21=["M21"], L22=["M22"], L23=["M23"], L24=["M24"])


def main(acceptance, crosswalk, out):
    raw = open(acceptance, "rb").read(); a = json.loads(raw); old = json.load(open(crosswalk)); rows = []
    for r in old["rows"]: rows.append(dict(id=r["id"], origin="v0.23.0 or earlier", recorded=r, xxv=sorted({m for l in r["xxiv"] for m in AGAIN.get(l, [])})))
    for c in a["criteria"]: rows.append(dict(id=c["id"], origin="v0.24.0", recorded=dict(status=c["status"], criterion=c["criterion"], actual=c["actual"]), xxv=AGAIN.get(c["id"], [])))
    assert len(rows) == 129 == len({r["id"] for r in rows}), len(rows)
    r = dict(previous="GENESIS-v0.24.0 acceptance.json", previousSHA256=hashlib.sha256(raw).hexdigest(), counts=dict(inherited=len(old["rows"]), xxiv=len(a["criteria"]), total=len(rows)), rows=rows, rule="a prior status is never edited; the erratum says what was wrong in its words")
    json.dump(r, open(out, "w"), indent=1, sort_keys=True); print(json.dumps(r["counts"]))


if __name__ == "__main__": main(*sys.argv[1:])
