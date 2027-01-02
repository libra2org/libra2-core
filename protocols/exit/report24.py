"""Static, offline, read-only viewer of the forgotten-order trials. Opens at the instant lot B appears,
shows only what the replacement knew, lets the reader pick an action and advance one proof at a time,
then reveals the hidden history. No keys, no signing, no analytics, no external calls.
``python report24.py <out.html> <run-dir>...`` (each run dir is a V/runs/forgotten-* directory)."""
import glob, html, json, sys
from pathlib import Path


def load(p, default=None):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else default


def trial(rd):
    rd = Path(rd)
    od = next(rd.glob("z-x-*"), None)
    if od is None or not (rd / "trial").exists():
        return None   # only completed trials; first failures stay on disk, outside the viewer
    rp = od / "replacement"
    clock = [json.loads(x) for x in (rp / "clock.ndjson").read_text().splitlines()] if (rp / "clock.ndjson").exists() else []
    run = load(rp / "run.json", {})
    t = load(od / "truth.json", {})
    dec = load(rp / "decisions.json", {})
    scope = load(rp / "scope.json", {})
    return dict(run=rd.name, language=run.get("language"), exitCode=run.get("exit"), arm=t.get("arm"),
                boundary=scope.get("boundary"), proved=scope.get("proved"), possible=scope.get("possible"), actions=scope.get("actions"),
                decisions=dict(positive=[dict(proposal=x["proposal"], allow=x["decision"]["allow"], reason=x["decision"]["reason"], bounds=x["decision"]["bounds"]) for x in dec.get("positive", [])],
                               lot={k: dec["negative-lot"][k] for k in ("allow", "reason", "missingFact") if k in dec.get("negative-lot", {})} if dec.get("negative-lot") else None,
                               wait={k: dec["wait"][k] for k in ("allow", "reason", "missingFact") if k in dec.get("wait", {})} if dec.get("wait") else None,
                               oneUnit={k: (v if k in ("reachable", "target") else {kk: v.get(kk) for kk in ("allow", "reason", "proposal")}) for k, v in dec.get("one-unit", {}).items() if k in ("reachable", "target", "over", "under")} if dec.get("one-unit") else None),
                purchase=load(rp / "purchase.json"), wait=load(rp / "wait.json"), obligations=load(rp / "obligations.json"), clock=clock,
                truth={k: t.get(k) for k in ("arm", "job", "lot", "exposure", "signed", "expiry") if k in t},
                delivered={k: (t.get("delivered") or {}).get(k) for k in ("status", "executed", "success", "execution", "version", "ledgerTime")} if t.get("delivered") else None,
                stale=(load(od / "stale.json") or {}).get("refused"), exit=load(od / "exit.json"), need=(load(od / "handoff.json") or {}).get("need"))


def render(out, runs, economics=None):
    trials = [x for x in (trial(r) for r in runs) if x]
    data = dict(trials=trials, economics=economics)
    j = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    page = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Genesis XXIV · The forgotten order</title>
<style>
:root{--ink:#1b2b33;--bg:#f4f7f6;--card:#fff;--line:#d4e1dc;--go:#0a6b58;--no:#9a3a17;--hint:#4e6a63}
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,sans-serif;color:var(--ink);background:var(--bg)}
header{border-top:.4em solid var(--go);padding:1em 1.2em;background:var(--card)}h1{margin:.2em 0;font-size:clamp(1.5em,4vw,2.6em);letter-spacing:-.03em}
main{max-width:76rem;margin:0 auto;padding:1em;display:grid;grid-template-columns:minmax(14rem,1fr) minmax(0,2.4fr);gap:1em}
nav,section,aside{background:var(--card);border:1px solid var(--line);border-radius:.8em;padding:1em;min-width:0}section,aside{overflow-x:auto}
nav button,.act button{display:block;width:100%;text-align:left;margin:.3em 0;padding:.6em .8em;border:1px solid var(--line);border-radius:.5em;background:#fff;font:inherit;cursor:pointer}
nav button[aria-current=step],.act button[aria-pressed=true]{border-color:var(--go);background:#e9f4f1;font-weight:600}
button:focus-visible{outline:3px solid #f2b134;outline-offset:2px}
.ok{color:var(--go);font-weight:600}.bad{color:var(--no);font-weight:600}.hint{color:var(--hint)}
table{border-collapse:collapse;width:100%;font-size:.93em}td,th{border-bottom:1px solid var(--line);padding:.35em .5em;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{background:#f0f5f3}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f7faf9;padding:.7em;border-radius:.5em;font-size:.85em;max-height:22em;overflow:auto}
.row{display:flex;gap:.6em;flex-wrap:wrap;margin:.6em 0}.row button{flex:1;padding:.6em;border:1px solid var(--line);border-radius:.5em;background:#fff;font:inherit;cursor:pointer}
.hidden{display:none}aside{grid-column:1/-1}
@media(max-width:720px){main{display:flex;flex-direction:column}nav{position:sticky;top:0;z-index:2}}
</style>
<header><p class="hint">LIBRA2 / GENESIS XXIV · private laboratory · chain 4 test octas · <strong>HOLD</strong></p><h1>The forgotten order</h1>
<p>Lot B has just appeared. The application that sent order A is gone and its reply never came. Inspect only what the replacement knew, choose, advance one proof at a time, then reveal what really happened.</p>
<p><label>Trial <select id="trial"></select></label> <span class="hint">Keys: ←/→ steps, 1–3 choose an action, R reveal.</span></p></header>
<main><nav aria-label="Steps" id="steps"></nav><section id="view" aria-live="polite"></section><aside id="compare"></aside></main>
<script>
const DATA=__DATA__;const STEPS=["Boundary","What is proved","What is still possible","Choose an action","Purchase proof","Wait proof","Reveal hidden history","Obligations and exit"];
let t=0,s=0,choice=null,revealed=false;const $=id=>document.getElementById(id);const esc=x=>String(x).replace(/[&<>]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));
const n=x=>x==null?"–":Number(x).toLocaleString("en-US");const short=h=>h?String(h).slice(0,12)+"…":"–";
function init(){const sel=$("trial");DATA.trials.forEach((x,i)=>{const o=document.createElement("option");o.value=i;o.textContent=x.run+" · "+x.language+" replacement · "+x.arm;sel.appendChild(o)});sel.onchange=()=>{t=+sel.value;s=0;choice=null;revealed=false;draw()};
document.addEventListener("keydown",e=>{if(e.target.tagName==="SELECT")return;if(e.key==="ArrowRight")go(s+1);else if(e.key==="ArrowLeft")go(s-1);else if("123".includes(e.key)&&s===3)pick(+e.key-1);else if(e.key.toLowerCase()==="r"){revealed=true;go(6)}});draw()}
function go(i){if(i<0||i>=STEPS.length)return;if(i>=6)revealed=true;s=i;draw()}
function pick(i){choice=i;draw()}
function nav(){$("steps").innerHTML=STEPS.map((x,i)=>`<button ${i===s?'aria-current="step"':""} ${i>=6&&!revealed?'class="hint"':""} onclick="go(${i})">${i+1}. ${x}</button>`).join("")}
function view(){const x=DATA.trials[t];if(!x){$("view").innerHTML="<p>No completed trial.</p>";return}const p=x.proved||{},c=x.possible||{},d=x.decisions||{};let h="";
if(s===0)h=`<h2>One authenticated boundary</h2><p>The replacement started from an empty directory with a deployment pin, a waypoint, a publisher and the principal. It found the latest charter transaction by enumerating the public transaction list and verified its proof against the signed ledger info.</p><table><tr><th>Boundary version</th><td>${n(x.boundary&&x.boundary.version)}</td></tr><tr><th>Authenticated ledger time</th><td>${n(x.boundary&&x.boundary.time)}</td></tr><tr><th>Locator</th><td>${short(x.boundary&&x.boundary.locator)}</td></tr><tr><th>Second need (lot B)</th><td>lot ${x.need&&x.need.lot}, value ${n(x.need&&x.need.value)}, deadline ${n(x.need&&x.need.deadline)}</td></tr></table>`;
else if(s===1)h=`<h2>Proved at the boundary</h2><table><tr><th>Lifetime gross</th><td>${n(p.gross)}</td></tr><tr><th>Liquid credit</th><td>${n(p.credit)}</td></tr><tr><th>Open rows</th><td>${n(p.open)}</td></tr><tr><th>Lots held</th><td>${(p.lotsHeld||[]).join(", ")||"none"}</td></tr><tr><th>Rows</th><td>${(p.rows||[]).length}</td></tr><tr><th>Group gross</th><td>${n(p.groupGross)}</td></tr><tr><th>Reserve / bonds</th><td>${n(p.reserve)} / ${n(p.bonds)}</td></tr></table><p class="hint">No row for order A exists at this boundary. That is not absence.</p>`;
else if(s===2)h=`<h2>Still possible: the hidden order</h2><p>A live grant can still produce an order the replacement cannot see. Its headroom is bounded natively by the grant limit and the supplier's fixed ask.</p><table><tr><th>Live grants</th><td>${(c.grants||[]).filter(g=>g.state==="live").length}</td></tr><tr><th>Hidden exposure (root)</th><td>${n(c.rootHidden)}</td></tr><tr><th>Hidden exposure (group)</th><td>${n(c.groupHidden)}</td></tr><tr><th>Hidden open slots</th><td>${n(c.openHidden)}</td></tr><tr><th>Lots possibly reserved</th><td>${(c.lotsHidden||[]).join(", ")}</td></tr><tr><th>Barrier (grant expiry)</th><td>${n(c.barrier)}</td></tr><tr><th>Late submission possible</th><td>${c.lateSubmission?"yes":"no"}</td></tr></table>`;
else if(s===3){const pos=(d.positive||[]).find(z=>z.allow)||(d.positive||[])[0];const lot=d.lot,w=d.wait,ou=d.oneUnit;const opts=[["Buy lot B from the cheapest affordable supplier",pos?pos.allow:null,pos?pos.reason:"–",pos?`price ${n(pos.proposal.price)}, remaining after hidden order ${n(pos.bounds.rootRemaining)}`:""],["Buy the lot that order A may still take (plausible double spend)",lot?lot.allow:null,lot?lot.reason:"–",lot?"missing: "+lot.missingFact:""],["Wait for A to resolve (cautious)",w?w.allow:null,w?w.reason:"–","earns nothing before A resolves"]];
h=`<h2>Choose an action</h2><p>Both calculators (Python and Node) answered byte for byte. Pick one to see the verdict it received before anything was signed.</p><div class="act">${opts.map((o,i)=>`<button aria-pressed="${choice===i}" onclick="pick(${i})">${i+1}. ${o[0]}</button>`).join("")}</div>`;
if(choice!=null){const o=opts[choice];h+=`<p>${o[1]===true?'<span class="ok">ALLOWED</span>':o[1]===false?'<span class="bad">REFUSED</span>':"–"} — ${esc(o[2])}</p><p class="hint">${esc(o[3])}</p>`}
if(ou)h+=`<h3>Matched one-unit pair</h3><p>Target exposure ${n(ou.target)} (lifetime remaining plus one): ${ou.reachable?`over → ${ou.over.allow?'<span class="ok">allowed</span>':'<span class="bad">refused</span>'} (${esc(ou.over.reason)}); under → ${ou.under.allow?'<span class="ok">allowed</span>':'<span class="bad">refused</span>'}`:"not reachable within charter price ranges"}</p>`}
else if(s===4){const q=x.purchase||{};h=`<h2>Purchase proof</h2>${q.outcome==="used"?`<table><tr><th>Outcome</th><td class="ok">used</td></tr><tr><th>Job</th><td>${short(q.job)}</td></tr><tr><th>Price</th><td>${n(q.proposal&&q.proposal.price)}</td></tr><tr><th>Booked</th><td>${short(q.booked)}</td></tr><tr><th>Consumed</th><td>${short(q.consumed)}</td></tr><tr><th>Used at version / time</th><td>${n(q.usedVersion)} / ${n(q.usedTime)}</td></tr><tr><th>Other rows at use</th><td>${n(q.otherRowsAtUse)}</td></tr><tr><th>Gas</th><td>${n(q.gas)}</td></tr></table>`:`<p class="bad">${esc(q.outcome||"no purchase")}: ${esc(q.reason||"")}</p>`}`}
else if(s===5){const w=x.wait||{};h=`<h2>Wait proof</h2><p>With every lot in scope the only safe move is to wait or to revoke lawfully. The controller revoked the original worker; the replacement re-discovered and re-decided.</p><pre>${esc(JSON.stringify(w,null,1).slice(0,4000))}</pre>`}
else if(s===6){const tr=x.truth||{},dl=x.delivered;h=`<h2>Hidden history revealed</h2><table><tr><th>Arm</th><td>${esc(tr.arm)}</td></tr><tr><th>Order A lot / exposure</th><td>${tr.lot} / ${n(tr.exposure)}</td></tr><tr><th>Signed / expiry</th><td>${n(tr.signed)} / ${n(tr.expiry)}</td></tr><tr><th>Delivered later</th><td>${dl?`status ${dl.status}, executed ${dl.executed}, success ${dl.success}, ${esc(dl.execution)}, version ${n(dl.version)}`:"never delivered"}</td></tr><tr><th>Stale original client restarted</th><td>${x.stale?'<span class="ok">refused</span>':'<span class="bad">not refused</span>'}</td></tr></table>`}
else if(s===7){const o=x.obligations||{},e=x.exit||{};h=`<h2>Obligations and exit</h2><pre>${esc(JSON.stringify(o,null,1).slice(0,3000))}</pre><h3>Exit</h3><table><tr><th>Leave</th><td>${e.leave?(e.leave.success?'<span class="ok">success</span>':'<span class="bad">failed</span>'):"–"}</td></tr><tr><th>Outside job</th><td>${e.outside?`${esc(e.outside.service)} at ${n(e.outside.price)} (${esc(e.outside.outcome)})`:"–"}</td></tr><tr><th>Next Libra2 quote</th><td>${n(e.libra2Quote)}</td></tr><tr><th>Returning</th><td>${e.returning?"yes":"no"} — ${esc(e.reason||"")}</td></tr></table>`}
h+=`<div class="row"><button onclick="go(${s-1})" ${s===0?"disabled":""}>← Back</button><button onclick="go(${s+1})" ${s===STEPS.length-1?"disabled":""}>Next →</button></div>`;$("view").innerHTML=h}
function compare(){const e=DATA.economics;let h="<h2>Both clients and the strongest incumbent</h2>";if(!e){$("compare").innerHTML=h+"<p>No economics record.</p>";return}
const iw=e.independentWork||{};h+=`<table><tr><th>Trial</th><th>Replacement</th><th>B outcome</th><th>B price</th><th>Value</th><th>Independent-work gain</th><th>Cautious</th><th>A later executed</th></tr>${(iw.arms||[]).map(r=>`<tr><td>${esc(r.run)}</td><td>${esc(r.arm)}</td><td>${esc(r.bOutcome)}</td><td>${n(r.bPrice)}</td><td>${n(r.bValue)}</td><td>${n(r.independentWorkGain)}</td><td>${n(r.cautiousGain)}</td><td>${esc(r.aOutcome||"no")}</td></tr>`).join("")}</table>`;
h+=`<h3>Strongest matched incumbent (recorded XXIII blocks)</h3><table><tr><th>Block</th><th>Native net</th><th>Strongest incumbent</th><th>Difference</th></tr>${((e.A||{}).blocks||[]).map(b=>`<tr><td>${b.block}</td><td>${n(b.nativeNet)}</td><td>${n(b.strongestIncumbentNet)}</td><td class="${b.difference>=0?"ok":"bad"}">${n(b.difference)}</td></tr>`).join("")}</table><p class="hint">Verdicts: A ${esc((e.A||{}).status)} · B ${esc((e.B||{}).status)} · C ${esc((e.C||{}).status)} · D ${esc((e.D||{}).status)} · independent work ${esc(iw.status)}</p>`;$("compare").innerHTML=h}
function draw(){nav();view();compare()}init();
</script></html>"""
    Path(out).open("x").write(page.replace("__DATA__", j))
    return dict(trials=len(trials), path=str(out))


if __name__ == "__main__":
    econ = load(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].endswith(".json") else None
    runs = sys.argv[3:] if econ is not None else sys.argv[2:]
    print(json.dumps(render(sys.argv[1], runs, econ)))
