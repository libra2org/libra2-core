"""Private file-only viewer. Exports aggregate metrics and ordinal labels."""

from report import R, json, reconcile

folder = R / (R / "cooperative").read_text().strip()


def read(n):
    return json.loads((folder / (n + ".json")).read_bytes())


report = reconcile(folder)
rows = read("native")
out = read("outcome")
orders = read("orders")
proof = read("reconstruction")


def first(op, role=None, success=True, after=0):
    return next(
        q["version"]
        for q in rows
        if q["function"] == op
        and (not role or q["role"] == role)
        and q["success"] == success
        and q["version"] > after
    )


timeline = [
    (
        first("create"),
        "Formation",
        "Seven roles, 11 capital, 10 protected. All purchases must use earnings.",
    ),
    (first("offer"), "First agreement", "A buyer accepts a quote for a cutting plan."),
    (orders[0]["version"], "First income", str(orders[0]["amount"]) + " octas credited."),
    (
        first("reserve"),
        "Budget race",
        "Only one concurrent reservation fits. The liability remains open.",
    ),
    (
        out["loss"],
        "Founder isolated",
        "Observed fault. Two seats and the founder mailbox become unavailable.",
    ),
    (out["appointment"], "Succession", "Controller and guardian install a new planner."),
    (
        first("transfer", after=out["appointment"]),
        "New buyer",
        "A fresh account receives its first allocation.",
    ),
    (
        first("settle", after=first("reserve", after=out["appointment"])),
        "Earned procurement",
        "A supplier receives payment before customer two pays.",
    ),
    (
        out["arrival"],
        "Recovered settlement",
        "A second validator reports the transaction by its precomputed hash. The consumer installs once.",
    ),
    (
        first("offer", "founder", False),
        "Founder returns",
        "The old planner can sign but the organization refuses the stale action.",
    ),
    (
        first("ratify", "guardian", False),
        "Dissolution denied",
        "Verifier compensation is still owed.",
    ),
    (
        max(t["version"] for t in rows if t["success"]),
        "Distribution",
        str(report["residual"]) + " octas distributed after the final obligation.",
    ),
]
data = {
    "Timeline": timeline,
    "Treasury": {k: v for k, v in report.items() if isinstance(v, int)},
    "Orders": [
        dict(
            version=o["version"],
            quote=o["amount"],
            pieces=o["terms"]["task"]["pieces"],
            width=o["terms"]["task"]["width"],
            layout=o["bins"],
            bids=[p["price"] for p in o["terms"]["bids"]],
            client=o["conversation"]["client"],
            gateway=o["conversation"]["gateway"],
            recovery=o.get("recovered_by"),
            signed_steps=len(o["conversation"]["steps"]),
        )
        for o in orders
    ],
    "AgentBFT": {
        "certified": proof["relationships"],
        "epochs": {
            e: {k: s[k] for k in ("policy", "checkpoint", "scores", "rank")}
            for e, s in proof["schedules"].items()
        },
    },
    "Accounts": report["fairness"],
}
if (R / "economics.json").exists():
    data["Simulation"] = json.loads((R / "economics.json").read_bytes())["cases"]["base"]["I_minus"]
text = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';script-src 'unsafe-inline'">
<title>AgentOrg | Founder loss</title>
<style>body{font:17px/1.55 system-ui;max-width:54rem;margin:5vh auto;padding:0 4vw;background:#0a191d;color:#def4ec}h1{font-size:clamp(2em,6vw,4em);line-height:1}h2,b{color:#9af7cf}button,select{font:inherit;padding:.5em;color:inherit;border:1px solid #79c0b8;background:#112c32;margin:.1em;cursor:pointer}button[aria-pressed=true]{background:#9af7cf;color:#112c32}article{padding:1rem;background:#123038;border-left:4px solid #9af7cf;margin:1em 0}input{width:100%;accent-color:#9af7cf}pre{white-space:pre-wrap;font:15px/1.4 monospace}</style>
<main><b>LIBRA2 / GENESIS XII / SINGLE HOST</b><h1>Who can act after the founder leaves?</h1>
<p>Native ledger versions and transfers verified from stopped replicas. Faults and factory use are local observations. Fees include the entire test. Simulation shows paired utility differences and bounds, in separate units.</p>
<nav aria-label="Evidence"></nav><article aria-live="polite"></article>
<label>Explore events or orders<input type="range" min="0" value="0"></label></main>
<script>const data=DATA_HERE;
const area=document.querySelector('article'), control=document.querySelector('input');
function show(key){
 for(const b of document.querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.textContent===key));
 const items=data[key], list=Array.isArray(items);
 control.parentNode.hidden=!list;
 control.max=list?items.length-1:0;control.value=0;
 control.oninput=()=>{const x=list?items[Number(control.value)]:items;
 const title=document.createElement('h2'), body=document.createElement('pre');
 title.textContent=key==='Timeline'?'Version '+x[0]+' / '+x[1]:key;
 body.textContent=key==='Timeline'?x[2]:JSON.stringify(x,null,2);area.replaceChildren(title,body)};
 control.oninput()}
for(const key of Object.keys(data)){let button=document.createElement('button');button.textContent=key;button.onclick=()=>show(key);document.querySelector('nav').append(button)}
show('Timeline')</script></html>"""
dest = R / "observatory.html"
dest.write_text(text.replace("DATA_HERE", json.dumps(data).replace("<", "\\u003c")))
print(dest)
