"""Both calculators over the whole model grid. Byte-identical canonical answers or a failure.

    python agree25.py <out.json>     writes the count, a digest of all answers and the small regression set
"""
import hashlib, json, os, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import calc, model25
from model25 import ID, NOW, U, ZERO


def vectors():
    for i, c in enumerate(model25.grid()):
        m = model25.market(c); pol = dict(principal=ID["P"], pin=m["pin"], workers={ID["W1"]: dict(maxExposure=10 * U, lots=list(c["lots"]))})
        for price, sup in ((2 * U, "SB2"), (3 * U, "SB3")):
            for lot in (0, 1): yield dict(op="decide", market=m, root=ID["P"], time=NOW, policy=pol, proposal=dict(price=price, ceiling=0, lot=lot, supplier=ID[sup], preferred=ZERO))
        yield dict(op="possible", market=m, root=ID["P"], time=NOW, policy=pol)
        if i % 4 == 0:
            yield dict(op="actions", market=m, root=ID["P"], time=NOW, policy=pol)
            gone = json.loads(json.dumps(m)); gone["people"][0]["retired"] = True
            yield dict(op="actions", market=gone, root=ID["P"], time=NOW)
            bad = json.loads(json.dumps(m)); bad["people"][0]["open"] += 1
            yield dict(op="proved", market=bad, root=ID["P"])


def main(out=None):
    qs = list(vectors()); mine = [calc.answer(q) for q in qs]
    p = subprocess.run([os.environ["NODE"], HERE / "agree25.mjs"], input="\n".join(map(json.dumps, qs)), text=True, capture_output=True, timeout=300)
    assert p.returncode == 0, p.stderr[-400:]
    other = p.stdout.split("\n")[:-1]; diff = [i for i, (a, b) in enumerate(zip(mine, other)) if a != b]
    r = dict(status="PASS" if not diff and len(other) == len(qs) else "FAIL", vectors=len(qs), disagreements=len(diff) + abs(len(qs) - len(other)),
             allows=sum('"allow":true' in a for a in mine), answers=hashlib.sha256("\n".join(mine).encode()).hexdigest())
    if diff: r["first"] = [qs[diff[0]], mine[diff[0]], other[diff[0]]]
    if out: Path(out).write_text(json.dumps(r, indent=1, sort_keys=True))
    print(json.dumps(r)[:1500]); return r["status"] != "PASS"


if __name__ == "__main__": sys.exit(main(*sys.argv[1:]))
