"""Preregister a new five-arm comparison. Keep differences in contract granularity visible."""
import os,secrets,sys,subprocess as sp,time,json,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'continuity'))
from study22 import put,sha,identity,run,PLAN,HERE,R,V,check
from audit22 import replay,runpath
from assess import comparison
from choice import digest,ARMS,POLICIES,mixed
from alternatives import execute,inspect

def start():
 native=R/'native';native.mkdir()
 d=R/'comparators';d.mkdir()
 exe=V/'tmp'/('quote-'+secrets.token_hex(12))
 sp.run(['go','build','-trimpath','-o',exe,HERE/'peer.go'],check=True,timeout=240,env=dict(os.environ,CGO_ENABLED='0',GOPROXY='off',GOWORK='off',GOTOOLCHAIN='local'))
 names=['market'+str(i) for i in range(3)]
 seeds=[secrets.token_hex(32) for i in names];blind=[secrets.token_hex(32) for i in names]
 for name,seed in zip(names,seeds):
  f=native/name;f.mkdir();(f/'input').write_text(seed+'\n')
 code={p.name:sha(p) for p in [Path(__file__),HERE/'assess.py',HERE/'choice.py',HERE/'peer.go',HERE/'alternatives.py']}
 put(native/'plan.json',dict(hashes=identity(),source=code,previousPlan=PLAN,scope='Precommitted XXII mechanisms on new opportunities. Native has three stages and coverage. Alternatives settle a complete rail. Differing guarantees prevent causal superiority.',start=time.time(),arms=ARMS,policies=POLICIES,blocks=3,opportunities=12,commitments=dict(zip(names,map(digest,seeds))),policySeeds=list(map(digest,blind)),floor=10000,relative=0.05,exe=sha(exe),stops='stop on failed safety, resource limit or STOP file. No replacement draw.'))
 (R/'freeze.sha256').write_text(sha(native/'plan.json')+'  native/plan.json\n')
 for i,(name,seed) in enumerate(zip(names,seeds)):
  if (R/'STOP').exists():raise SystemExit(3)
  arms={}
  for mode in ARMS:
   path=d/(name+'-'+mode)
   execute(path,exe,mode,seed)
   arms[mode]=inspect(path)
  policies={p:mixed(d/(name+'-'+p),exe,p,blind[i]) for p in POLICIES}
  put(d/(name+'.json'),dict(choice=policies,matched=arms))
 put(d/'revealed.json',blind)
 for i,name in enumerate(names):
  check(not (R/'STOP').exists() and shutil.disk_usage(R).free>40*1024**3)
  run(name)
  root=native/name
  result=replay(runpath(root),V/'blst.dylib')
  put(root/'report.json',result)
  metrics=comparison(json.loads((d/(name+'.json')).read_text()),i)
  put(R/(name+'.json'),metrics)
  print(json.dumps(metrics),flush=True)
if __name__=='__main__':start()
