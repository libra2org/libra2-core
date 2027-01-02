"""Generate a static, offline receipt viewer from locally verified facts."""

import html, json, os
from pathlib import Path
from effects import strict, check


def render(root):
    data = strict((root / "invoices.json").read_bytes())
    check(0 < len(data) <= 150)

    def e(s):
        return html.escape(str(s))

    links = []
    sections = []
    for i, row in enumerate(data):
        title = e(row["title"])
        links.append(f'<a href="#t{i}">{title}</a>')
        steps = "".join(
            "<li><b>" + e(label) + "</b><p>" + e(value) + "</p></li>"
            for label, value in row["steps"]
        )
        sections.append(
            f'<article id="t{i}"><h2>{title}</h2><ol>{steps}</ol><details><summary>View verified record</summary><pre>{e(json.dumps(row["record"],indent=2))}</pre></details><a href="#list">All records</a></article>'
        )
    style = """body{max-width:74rem;margin:3em auto;padding:0 1.4em;font:16px/1.55 system-ui;color:#193544;background:#f3f7f6}h1{font-size:clamp(2em,5vw,3.8em);line-height:1.05;letter-spacing:-.05em}header{border-top:.4em solid #086c5a}strong{color:#923d17}main{display:grid;grid-template-columns:minmax(13rem,1fr) minmax(0,2fr);gap:1.6em}article,nav{background:white;border:1px solid #d5e3df;padding:1.5em;border-radius:1em}article{display:none}article:target,section:not(:has(:target)) article:first-child{display:block}a,summary{display:block;color:#07624f;padding:.6em 0;cursor:pointer}nav a{border-bottom:1px solid #e5eeea}nav{max-height:65vh;overflow:auto}article h2{margin-top:0}pre,p{white-space:pre-wrap;overflow-wrap:anywhere}li{padding-left:.5em}li::marker{color:#06715a;font-weight:bold}@media(max-width:720px){main{display:flex;flex-direction:column}nav{max-height:14em}}"""
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src &#39;none&#39;\x3b style-src &#39;unsafe-inline&#39;"><title>Genesis XXIII · Evidence</title><style>'
        + style
        + '</style><header><p>LIBRA2 / GENESIS XXIII &nbsp; · &nbsp; <strong>HOLD</strong></p><h1>The second client</h1><p>Private laboratory · Chain 4 test octas · Signed bilateral claims use separate books.</p></header><main><nav id="list" aria-label="Transactions">'
        + "".join(links)
        + "</nav><section>"
        + "".join(sections)
        + "</section></main></html>"
    )
    with (root / "observatory.html").open("x") as f:
        f.write(page)
    return {"invoices": len(data)}
