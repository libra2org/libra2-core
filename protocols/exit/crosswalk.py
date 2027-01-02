"""Machine-readable crosswalk of all 105 prior rows (83 inherited B-rows, 22 XXIII S-rows) into XXIV.

Nothing prior is rewritten. Each prior row keeps its recorded status; the crosswalk states
how XXIV treats it: retained as recorded, re-tested (with the XXIV criterion that re-tests
it), or superseded in scope (with the reason). ``python crosswalk.py <xxiii-acceptance.json> <out.json>``.
"""

import hashlib, json, sys

RETEST = {
    "S01": ["L01"], "S02": ["L02"], "S03": ["L03", "L04"], "S04": ["L05"], "S05": ["L06"], "S06": ["L07"],
    "S07": ["L08"], "S08": ["L09"], "S09": ["L10"], "S10": ["L11"], "S11": ["L12"], "S12": ["L13"],
    "S13": ["L14"], "S14": ["L15"], "S15": ["L16"], "S16": ["L17"], "S17": ["L18"], "S18": ["L19"],
    "S19": ["L20"], "S20": ["L21"], "S21": ["L22"], "S22": ["L23", "L24"],
}


def main(src, out):
    raw = open(src, "rb").read()
    a = json.loads(raw)
    rows = []
    for bid, via in sorted(a["mapping"].items()):
        rows.append(dict(id=bid, kind="inherited", recordedVia=via, status="retained", xxiv=sorted({l for s in via for l in RETEST.get(s, [])}),
                         note="inherited row kept as recorded; reached in XXIV only through the XXIII rows that carried it"))
    for c in a["criteria"]:
        rows.append(dict(id=c["id"], kind="xxiii", recordedStatus=c["status"], criterion=c["criterion"], status="re-tested" if c["id"] in RETEST else "retained",
                         xxiv=RETEST.get(c["id"], []), note="status as recorded in v0.23.0; XXIV adds evidence, never edits the seal"))
    assert len(rows) == 105, len(rows)
    report = dict(previous="GENESIS-v0.23.0 acceptance.json", previousSHA256=hashlib.sha256(raw).hexdigest(), rows=rows,
                  counts=dict(inherited=83, xxiii=22, total=len(rows)))
    json.dump(report, open(out, "w"), indent=1, sort_keys=True)
    print(json.dumps(report["counts"]), report["previousSHA256"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
