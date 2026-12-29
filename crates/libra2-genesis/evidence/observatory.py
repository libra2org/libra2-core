"""Private offline view. Embed summary data only. No signing, network or file APIs."""

from pathlib import Path
import os, json
from check import load


def render(r):
    study = load(r / "study.json")
    stream = load(r / "native-projection.json")
    forks = load(r / "native-forks.json")
    data = dict(
        study=study,
        stream=stream,
        elapsed={k: load(r / v / "elapsed.json") for k, v in forks.items()},
    )
    text = PAGE.replace(
        "__MEASUREMENTS__",
        json.dumps(data, separators=(",", ":")).replace("<", "\\u003c"),
    )
    (r / "observatory.html").write_text(text)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>Libra2 · Evidence observatory</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f5f0;color:#182e31;font:16px/1.48 -apple-system,system-ui,sans-serif}
main{max-width:1180px;margin:auto;padding:32px 4vw 80px}header,section{padding:18px 0 30px;border-bottom:1px solid #b5c5c2}
small,.tag,th{font:600 12px/1.4 ui-monospace,monospace;text-transform:uppercase;letter-spacing:.065em;color:#3a6560}
h1,h2,p{margin:.38em 0}h1{font:normal clamp(34px,6vw,62px)/1.05 Georgia,serif;letter-spacing:-.04em}h2{font-size:24px;font-weight:600}
p{max-width:76ch}.row,.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(245px,1fr));gap:12px;margin-top:18px}
article{background:white;border-radius:10px;padding:17px;border-top:4px solid #187267}
.wait{border-color:#bc5a26;background:#fff6e9}.big{display:block;font-size:29px;font-weight:650;font-variant-numeric:tabular-nums}
button,select{font:inherit;padding:8px 15px;border-radius:6px;margin:12px 5px 0 0;background:#155d58;color:white;border:0;cursor:pointer}
button:disabled{opacity:.5}button:focus-visible,select:focus-visible{outline:3px solid #d57d1f}button+button{color:#155d58;border:1px solid;background:transparent}
.money{display:flex;height:10px;border-radius:5px;overflow:hidden;margin:14px 0 8px}.scroll{overflow:auto}
table{font-size:14px;width:100%;border-collapse:collapse;margin:15px 0;white-space:nowrap}th,td{text-align:right;padding:10px 7px;border-bottom:1px solid #cad4d1;font-variant-numeric:tabular-nums}td:first-child,th:first-child{text-align:left}
tr:hover{background:#ebeee8}.risk{color:#9d411e;font-weight:650}summary{cursor:pointer}.event{font:13px ui-monospace,monospace;color:#536365;margin:8px 0}
</style></head>
<body><main>
<header><small>Libra2 / Genesis 0.6.0 · Read only · One host</small>
<h1>When the receipt disappears</h1>
<p>One cut item. Three agents. The planner starts with the same information in each deployment. Advance the evidence one finalized event at a time.</p>
<div id="stats" class="stats"></div></header>
<section><small>01 / Native recovery</small><h2>What can safely happen next?</h2>
<button id="next">Reveal next event →</button><button id="reset">Start over</button>
<div id="tracks" class="row" aria-live="polite"></div>
<p class="event">Balance bar · A green / B blue / C purple / held orange · 300 units</p>
<details><summary>Inspect all eight paths and the cost of inquiries</summary><div id="all"></div></details></section>
<section><small>02 / Conditional reliability</small><h2>When B failed, who was available?</h2>
<p>The evaluator alone can see both alternatives. The table compares available rescues to actual reservations in the selected reversal world.</p>
<div id="reversal"></div><h2>Adaptive minus fixed standby</h2><p>Paired world estimates with simultaneous intervals. A negative difference favors fixed standby.</p><div id="uncertainty"></div>
<details><summary>All direct cohorts · 30 demands per world</summary><div id="groups"></div></details></section>
<section><small>03 / Matched work</small><h2>What did finality cost?</h2>
<p>Each comparison below covers one world per scenario. Filter by the failure environment. The historical premium target was 0.23611 modeled units per on-time completion.</p>
<select id="case" aria-label="Failure environment"><option>reversal</option><option>independent</option><option>outage</option></select><div id="live"></div>
<p>0 uses sequential approvals and individual ticks. 1 overlaps approvals. 2 combines ticks up to the next boundary. 3 combines both. Network traffic includes unrelated loopback activity.</p>
<div id="failures"></div></section>
<footer><p>Single Mac · Synthetic materials · No hardware identity or physical independence claim. Timing varies under host load.</p></footer>
<script>
const data=__MEASUREMENTS__,s=data.study,el=id=>document.getElementById(id),fmt=x=>x==null?'—':x.toFixed(2)
const table=(id,cols,rows)=>el(id).innerHTML='<div class="scroll"><table><thead><tr>'+cols.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(h=>'<td>'+h+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
const cards=[['Unresolved primary',data.elapsed.evidence_missing.held+' held'],['Unresolved backup',data.elapsed.lost_standby_reply.held+' held'],['Failed attempts',s.retries.length],['Learning',s.learning]]
el('stats').innerHTML=cards.map(([k,v],i)=>'<article class="'+(i<3?'wait':'')+'"><small>'+k+'</small><span class="big">'+v+'</span></article>').join('')
const selected=['primary_confirmed_late','safe_substitution','evidence_missing']
const labels={start:'Acknowledgement missing',tick:'Clock advanced',B_effect:'B completion proved',B_fenced_none:'B fenced, no effect',C_dispatched:'C dispatched',C_effect:'C completion proved',C_fenced_none:'C fenced, no effect',apply:'Result consumed'}
let pos=0
function timeline(){
 el('tracks').innerHTML=selected.map((name,i)=>{
  let list=data.stream[name],x=list[Math.min(pos,list.length-1)],b=x.state,h=b.reserve+b.bond
  let text=b.applied?'Consumed once. No further payment.':b.accepted?'Apply once. Substitution forbidden.':b.phase==='C_ready'?'B is fenced. C may finish.':b.phase==='unknown_C'?'Seek C evidence. Keep the reserve.':'Seek evidence. No substitute or refund.'
  let bar=[...b.cash,h].map((n,i)=>'<div style="width:'+n/3+'%;background:'+['#14645a','#4e719d','#9371aa','#d17230'][i]+'"></div>').join('')
  return '<article class="'+(h?'wait':'')+'"><small>World '+['X','Y','Z'][i]+' · Tick '+b.tick+'</small><span class="big">'+h+' held</span><b>'+labels[x.event]+'</b><div class="money">'+bar+'</div>A '+b.cash[0]+'　B '+b.cash[1]+'　C '+b.cash[2]+'<p>'+text+'</p><div class="event">Cut material · '+b.material+'</div></article>'
 }).join('')
 el('next').disabled=selected.every(k=>data.stream[k].length<=pos+1)
}
el('next').onclick=()=>{pos++;timeline()};el('reset').onclick=()=>{pos=0;timeline()};timeline()
table('all',['Path','Final A/B/C','Held','Material','Seconds','Info cost'],Object.entries(data.stream).map(([k,x])=>{let b=x.at(-1).state;return [k.replaceAll('_',' '),b.cash.join(' / '),b.bond+b.reserve,b.material,fmt(data.elapsed[k].ms/1000),fmt(data.elapsed[k].units)]}))
table('reversal',['Policy · shift','B failures','C / D available','C / D estimated','C / D reserved','Rescued'],Object.entries(s.plots).flatMap(([k,rows])=>rows.map((v,i)=>[k+' · '+(i+1),v.n,v.available.join(' / '),v.estimates.map(fmt).join(' / '),v.reserved.join(' / '),v.rescued])))
const interval=x=>fmt(x[0])+' ['+fmt(x[1])+', '+fmt(x[2])+']'
table('uncertainty',['Environment','Units / demand','On-time share'],Object.entries(s.comparisons).map(([k,v])=>[k,interval(v.full),interval(v.on)]))
table('groups',['Strategy','Released','On time','Reserved','Wasted','Held','Regret','Brier','Full / demand'],Object.entries(s.groups).sort().map(([k,x])=>[k,x.released,x.on,x.options,x.wasted,x.held,x.regret,fmt(x.brier),fmt(x.full)]))
function costs(){
 let rows=Object.entries(s.live).filter(([k])=>k.startsWith(el('case').value+'/'))
 table('live',['Route','On time','Held','p95 s','Unit-s / on time','Old / demand','Full / demand','Old premium'],rows.map(([k,x])=>[k.split('/').slice(1).join(' · '),x.on,x.held,fmt(x.p95),fmt(x.capital),fmt(x.old),fmt(x.full),fmt(s.counter.find(a=>a.label===k)?.extra)]))
 let t=document.createElement('div');t.id='components';el('live').appendChild(t)
 table('components',['Modeled costs','Time','CPU','Network','Storage','Capital','Evidence','Gas units'],rows.map(([k,x])=>[k.split('/').slice(1).join(' · '),...['time','cpu','network','storage','capital','observations'].map(i=>fmt(x.parts[i])),x.gas]))
}
el('case').onchange=costs;costs()
table('failures',['Failed attempts','Released','Applied','Held','Seconds lost'],s.retries.map(x=>{let v=s.attempts['failure-'+x.idx+'-0.json'];return [x.row.join(' · '),v.released,v.applied,v.held,fmt(x.seconds)]}))
</script></main></body></html>"""
if __name__ == "__main__":
    render(Path(os.environ["R"]))
