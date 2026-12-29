"""Separate prospective trial. Never select replacement observations."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from random import Random
from statistics import mean,stdev
import json
import os
import re
import subprocess
import sys

ROOT=Path(os.environ["R"])
DIR=ROOT/"paired"
ARMS=["native","adaptive"]


def run(cell):
    block,mode=cell
    path=DIR/f"{block}-{mode}.log"
    if path.exists() or (DIR/"stop").exists():
        return
    with path.open("xb") as out:
        result=subprocess.run([sys.executable,"-B",Path(__file__).with_name("campaign.py"),
                               "trial",str(block),mode],stdout=out,stderr=subprocess.STDOUT)
    print(block,mode,result.returncode,flush=True)


def report():
    rows=[]
    pairs=[]
    for b in range(750,770):
        pair=[]
        for mode in ARMS:
            log=DIR/f"{b}-{mode}.log"
            if not log.exists():
                continue
            folder=log.read_text().split("\n")[0]
            assert re.fullmatch("z-x-"+mode+"-[0-9]+",folder)
            path=ROOT/folder/"trial.json"
            row=json.loads(path.read_bytes()) if path.exists() else dict(failed=True,folder=folder)
            rows.append(row)
            if not row["failed"]:
                assert row["block"]==b and row["mode"]==mode and row["completed"]==12 and not row["conflicts"]
                pair.append(row)
        if len(pair)==2:
            pairs.append(pair)
    out=dict(attempts=len(rows),complete_pairs=len(pairs),failed=[r for r in rows if r["failed"]],
             completed=sum(r.get("completed",0) for r in rows),rows=rows)
    if pairs:
        for key in ("tps","p50","p95","p99","cpu","timeouts","hhi","shortened","gas","lock"):
            delta=[a[key]-s[key] for s,a in pairs]
            avg=mean(delta)
            r={mode:mean(p[j][key] for p in pairs) for j,mode in enumerate(ARMS)}
            r["difference"]=avg
            if len(delta)>1:
                # Rounded-up two-sided Student t critical values by df.
                t=[0,12.707,4.303,3.183,2.777,2.571,2.447,2.365,2.307,2.263,
                   2.229,2.201,2.179,2.161,2.145,2.132,2.120,2.110,2.101,2.094][len(delta)-1]
                margin=t*stdev(delta)/len(delta)**.5
                r["ci95"]=[avg-margin,avg+margin]
            out[key]=r
    (DIR/"report.json").write_text(json.dumps(out,indent=2))
    print({k:v for k,v in out.items() if k not in ("failed","rows")})


if __name__=="__main__":
    DIR.mkdir(exist_ok=True)
    if "--report" not in sys.argv:
        rng=Random(712209)
        cells=[(b,m) for b in range(750,770) for m in rng.sample(ARMS,2)]
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(run,cells))
    report()
