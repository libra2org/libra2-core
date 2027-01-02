"""Offline viewer of Genesis XXV. One file, no network, no key. ``python report25.py <out.html>``"""
import json, os, sys
from pathlib import Path

V = Path(os.environ["V"]); O = V / "release"
read = lambda p: json.loads(Path(p).read_text()) if Path(p).exists() else None


def facts(name):
    d = V / "runs" / name
    if not (d / "trial").exists(): return None
    o, = d.glob("z-x-*"); f = read(o / "facts.json"); f["run"] = name; rows = [json.loads(s) for s in (o / "attempts.ndjson").read_text().splitlines()]
    want = {r["n"]: r for r in rows if r["event"] == "expect" and r["n"]}; names = {v: k for k, v in read(o / "anchor.json")["addresses"].items()}
    f["tries"] = [dict(by=want[r["n"]]["by"], op=want[r["n"]]["op"], why=want[r["n"]].get("why"), got=r["outcome"], gas=r.get("gas"), version=r.get("version"), root=next((names[a] for a in want[r["n"]]["args"] if a in names), None)) for r in rows if r["event"] == "got" and r["n"]]
    c = next(iter(sorted(o.glob("replacement*/clock.ndjson"))), None); f["clock"] = [json.loads(s) for s in c.read_text().splitlines()] if c else []; return f


PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Genesis XXV: the right to return</title><style>
:root{--ink:#16211f;--soft:#53625f;--bg:#f6f4ee;--card:#fffdf8;--line:#d9d4c6;--go:#0b6b57;--no:#a23b1c;--mark:#e9b949;color-scheme:light}
@media(prefers-color-scheme:dark){:root{--ink:#e9ece7;--soft:#a5b2ad;--bg:#121816;--card:#1a2220;--line:#33403c;--go:#5cc9ae;--no:#f08f6d;--mark:#e9b949;color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;font:17px/1.55 Charter,Georgia,serif;color:var(--ink);background:var(--bg)}main{max-width:62rem;margin:0 auto;padding:1.2rem}
h1{font-size:clamp(1.9rem,5.5vw,3.4rem);line-height:1.05;letter-spacing:-.02em;margin:.6rem 0}h2{margin:2.6rem 0 .4rem;font-size:1.5rem}p{max-width:44rem}small,.soft{color:var(--soft)}
button,select{font:600 .95rem/1.2 system-ui,sans-serif;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:.5rem;padding:.65rem .8rem;cursor:pointer;min-height:44px}button[aria-pressed=true]{background:var(--ink);color:var(--bg)}
:focus-visible{outline:3px solid var(--mark);outline-offset:2px}.steps{display:flex;gap:.4rem;flex-wrap:wrap;margin:1rem 0}.stage{background:var(--card);border:1px solid var(--line);border-radius:.9rem;padding:1.1rem 1.3rem}
.door{display:grid;grid-template-columns:repeat(auto-fit,minmax(9.5rem,1fr));gap:.9rem;margin:1rem 0 0}.door div{border-top:3px solid var(--line);padding-top:.4rem}.door b{display:block;font:700 1.25rem/1.3 system-ui,sans-serif;font-variant-numeric:tabular-nums}.door .same{border-color:var(--go)}.door .new{border-color:var(--mark)}
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(16rem,1fr));gap:1rem}.ok{color:var(--go)}.bad{color:var(--no)}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font:.9rem/1.4 system-ui,sans-serif;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:.5rem .6rem;border-bottom:1px solid var(--line);vertical-align:top}td.n,th.n{text-align:right}
.bar{display:grid;grid-template-columns:8.5rem 1fr 7.5rem;gap:.6rem;align-items:center;font:.9rem system-ui,sans-serif;margin:.3rem 0}.bar i{display:block;height:1.1rem;background:var(--soft);border-radius:.2rem}.bar i.a{background:var(--go)}.bar span:last-child{text-align:right;font-variant-numeric:tabular-nums}
</style><main><small>Libra2 Genesis XXV. Private laboratory, chain 4, test octas. Network decision: HOLD.</small><h1 id="title"></h1><p id="lead"></p>
<label>Run <select id="run"></select></label><div class="steps" id="steps" role="group" aria-label="Stages"></div><section class="stage" id="stage" aria-live="polite"></section>
<h2>The signature that arrived late</h2><p>Before it left, the customer had signed one more order. Nobody knew. It was delivered after the return, on two charters that differ by one block of code.</p><div class="pair" id="late"></div>
<h2>Would anyone come back by choice?</h2><p id="marketlead"></p><div id="market"></div>
<h2>Everything that was tried</h2><p>The expected outcome was written down before each attempt.</p><div class="steps"><label>Trial <select id="trial"></select></label> <label>Show <select id="show"><option value="">all</option><option value="abort">aborts only</option></select></label></div><div class="scroll"><table><thead><tr><th>Who</th><th>What</th><th>Outcome</th><th class="n">Gas</th><th>Why it must fail</th></tr></thead><tbody id="tries"></tbody></table></div>
<h2>Claims</h2><div class="scroll"><table><thead><tr><th>ID</th><th>Status</th><th>Evidence</th><th>Next test</th></tr></thead><tbody id="claims"></tbody></table></div></main><script>
const D=__DATA__,$=i=>document.getElementById(i),n=x=>x==null?"none":Number(x).toLocaleString("en-US"),esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let r=0,s=0;const R=D.returns;
const STAGE=x=>{const c=x.client.result,b=c.before,a=c.after,w=x.withheld,o=(x.decision||{}).options||[],best=o.find(q=>q.route===(x.decision||{}).chosen)||{};return[
["It bought",`The customer bought one cut and used it. Then the program it relied on was destroyed, with one signed order still unsent.`,[["Used for life",n(x.before.gross)+" of 1,000,000","same"],["Lot consumed","number 0","same"],["Unsent order","1","new"]]],
["It left",`It retired, withdrew everything, and gave an independent job to an outside provider at ${n(x.outside.price)}.`,[["Used for life",n(x.gone.gross),"same"],["Money left inside",n(x.gone.credit),""],["Outside job",x.outside.outcome,"same"]]],
["It compared",`A ${esc(x.client.language)} program started from an empty directory. It proved the account complete through version ${n(x.client.scope.completeThrough)} and compared both offers, with the cost of coming back included.`,[["Outside price",n((o[0]||{}).price),""],["Libra2 price",n(best.price),"new"],["Cost of returning in gas",n(best.gas),""],["Old grants that would die",n(b.dies),""]]],
["It came back",`Two offices consented, one after the other. The customer signed last. Nothing it had used was given back.`,[["Used for life",n(b.gross),"same"],["Worker slots left",n(b.slotsLeft),"same"],["Lot consumed",b.lotsHeld.map(z=>"number "+z).join(", "),"same"],["Generation",b.generation,"same"]]],
["It bought again",`The new order was delivered, checked and paid.`,[["Used for life",n(a.gross),"new"],["Still allowed",n(a.remaining),"new"],["Worker slots left",n(a.slotsLeft),"new"],["Gas for everything",n(c.gas),""]]],
["The late order",w.outcome==="OK"?`The old signature executed. This is the control charter.`:`The old order arrived and aborted. Nothing was debited.`,[["Outcome",w.outcome,w.outcome==="OK"?"":"same"],["Gas",n(w.gas),""],["Version",n(w.version),""]]]]};
function draw(){const x=R[r],st=STAGE(x);$("steps").innerHTML=st.map((q,i)=>`<button aria-pressed="${i===s}" data-i="${i}">${q[0]}</button>`).join("");const q=st[s];$("stage").innerHTML=`<p>${q[1]}</p><div class="door">${q[2].map(z=>`<div class="${z[2]}"><small>${z[0]}</small><b>${esc(z[1])}</b></div>`).join("")}</div>`;$("steps").querySelectorAll("button").forEach(b=>b.onclick=()=>{s=+b.dataset.i;draw();$("steps").children[s].focus()})}
addEventListener("keydown",e=>{if(/SELECT/.test(e.target.tagName))return;if(e.key==="ArrowRight"&&s<5){s++;draw()}if(e.key==="ArrowLeft"&&s>0){s--;draw()}});
$("run").innerHTML=R.map((x,i)=>`<option value="${i}">${esc(x.client.language)} client, ${esc(x.charter)} charter</option>`).join("");$("run").onchange=e=>{r=+e.target.value;draw()};
const f=R[0];$("title").textContent=`It left at ${n(f.before.gross)}. It came back at ${n(f.before.gross)}.`;$("lead").textContent="A customer used part of its lifetime limit, lost its program, left, and worked elsewhere. This is what happened when it returned. Use the arrow keys.";
$("late").innerHTML=D.late.map(x=>`<div class="stage"><small>${esc(x.charter)} charter, returned by ${esc(x.by)}</small><p><b class="${x.withheld.outcome==="OK"?"bad":"ok"}">${x.withheld.outcome==="OK"?"It executed":"It aborted ("+esc(x.withheld.outcome)+")"}</b></p><small>version ${n(x.withheld.version)}, gas ${n(x.withheld.gas)}</small></div>`).join("");
const E=D.economy;if(E){const back=E.blocks.filter(b=>b.adaptive.returns).length,ord=E.blocks.reduce((a,b)=>a+b.adaptive.orders,0);$("marketlead").textContent=`Three blocks were frozen before their seeds were opened: twelve opportunities each, costs drawn from one distribution for everybody. A customer came back in ${back} of 3 blocks and Libra2 won ${ord} of 36 opportunities.`;
$("market").innerHTML=E.blocks.map((b,i)=>{const v=[["Always outside",b.loyal.net],["Price only",b.optimizer.net],["Learns from its past",b.adaptive.net,"a"],["Libra2 only",b.native]],m=Math.max(1,...v.map(z=>Math.abs(z[1])));return`<h3>Block ${i+1}</h3>`+v.map(z=>`<div class="bar"><span>${z[0]}</span><i class="${z[2]||""}" style="width:${Math.max(1,Math.abs(z[1])/m*100)}%;${z[1]<0?"background:var(--no)":""}"></i><span>${n(z[1])}</span></div>`).join("")}).join("")}
const T=D.trials;$("trial").innerHTML=T.map((x,i)=>`<option value="${i}">${esc(x.run)}</option>`).join("");function tries(){const x=T[+$("trial").value],k=$("show").value;$("tries").innerHTML=x.tries.filter(t=>!k||t.got!=="OK").map(t=>`<tr><td>${esc(t.by)}</td><td>${esc(t.op)}${t.root&&t.root!==t.by?" for "+esc(t.root):""}</td><td class="${t.got==="OK"?"ok":"bad"}">${esc(t.got)}</td><td class="n">${n(t.gas)}</td><td>${esc(t.why)}</td></tr>`).join("")}$("trial").onchange=$("show").onchange=tries;tries();
$("claims").innerHTML=(D.claims||[]).map(c=>`<tr><td>${c.id}</td><td>${c.status}</td><td>${esc(c.actual)}</td><td>${esc(c.nextTest)}</td></tr>`).join("")||"<tr><td colspan=4>Not scored yet.</td></tr>";draw()</script></html>"""


def main(out):
    runs = sorted(d.name for d in (V / "runs").iterdir() if (d / "trial").exists() and not d.name.startswith("devmarket")); got = [f for f in map(facts, runs) if f]; ret = []
    for f in got:
        if f["kind"] == "returning":
            o, = (V / "runs" / f["run"]).glob("z-x-*"); ret.append({k: f.get(k) for k in ("run", "charter", "before", "gone", "outside", "client", "withheld")}); ret[-1]["decision"] = read(next(o.glob("replacement*/decision.json")))
    late = [dict(charter=f["charter"], by="client, " + f["client"]["language"] if f["kind"] == "returning" else "step by step", withheld=f["withheld"]) for f in got if f["kind"] in ("returning", "naive")]
    ret.sort(key=lambda x: (x["charter"] != "return", x["client"]["language"] != "python")); acc = read(O / "acceptance.json")
    data = dict(returns=ret, late=late, trials=[dict(run=f["run"], tries=f["tries"]) for f in got], economy=read(O / "economy.json"), claims=[{k: c[k] for k in ("id", "status", "actual", "nextTest")} for c in acc["criteria"]] if acc else None)
    Path(out).write_text(PAGE.replace("__DATA__", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))); print(json.dumps(dict(runs=len(got), returns=len(ret))))


if __name__ == "__main__": main(sys.argv[1])
