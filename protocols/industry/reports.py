"""Read-only verification, lab cost reports and private export views."""

import json
import shutil
import subprocess as sp
import tempfile
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from html import escape

from policy import check, use_product, ZERO
from study import V, R, HERE, cases, get, put, digest
from audit21 import runpath, publication
from portable import verify
from revision import material


def rebuild(folder):
    root = runpath(folder)
    c = get(root / "anchor.json")
    pub = c["addresses"]["publisher"]
    check(len(bytes.fromhex(pub)) == 32 and len(pub) == 64)
    with tempfile.TemporaryDirectory() as tmp:
        package = Path(tmp) / "package"
        dest = Path(tmp) / "payload.json"
        (package / "sources").mkdir(parents=True)
        (package / "sources/industry.move").write_bytes(material(c["source"]))
        (package.parent / "libra2-move").symlink_to(
            HERE.parents[1] / "libra2-move", target_is_directory=True
        )
        (package / "Move.toml").write_text(
            (HERE / "workshop/Move.toml")
            .read_text()
            .replace("../../../libra2-move", "../libra2-move")
        )
        sp.run(
            [
                Path(os.environ["BIN"]) / "libra2",
                "move",
                "build-publish-payload",
                "--package-dir",
                package,
                "--named-addresses",
                "institution=0x" + pub,
                "--included-artifacts",
                "none",
                "--json-output-file",
                dest,
                "--skip-fetch-latest-git-deps",
                "--assume-yes",
            ],
            check=True,
            timeout=900,
            stdout=sp.DEVNULL,
        )
        args = publication(dest, c["payload"])
    (tx,) = [
        r
        for r in get(root / "verified-users.json")
        if r["function"] == "publish_package_txn"
    ]
    check(tx["success"] and tx["sender"] == pub and tx["args"] == args)
    return dict(name=folder.name, transaction=tx["hash"], payload=c["payload"])


def compare(folders):
    pins = set()
    anchors = set()
    identities = set()
    for i, d in enumerate(folders):
        root = runpath(d)
        c = get(root / "anchor.json")
        other = get(runpath(folders[i - 1]) / "anchor.json")
        check(c["pin"] not in pins and c["waypoint"] not in anchors)
        pins.add(c["pin"])
        anchors.add(c["waypoint"])
        keys = set(c["addresses"].values())
        check(keys.isdisjoint(identities), "reused address")
        identities.update(keys)
        txs = get(root / "verified-users.json")
        sample = next(t for t in txs if t["function"] == "consume")
        h = sample["hash"][2:]
        proof = (root / "proofs" / (h + ".bcs")).read_bytes()
        args = [
            proof,
            c["waypoint"],
            h,
            c["pin"],
            c["addresses"]["publisher"],
            V / "blst.dylib",
        ]
        check(verify(*args)["method"] == "consume")
        controls = [
            (1, other["waypoint"]),
            (2, next(t["hash"][2:] for t in txs if t["function"] == "order")),
            (3, other["pin"]),
            (4, other["addresses"]["publisher"]),
            (0, proof[:-1]),
            (0, proof + b"\0"),
            (0, proof[:16] + bytes([proof[16] ^ 1]) + proof[17:]),
        ]
        for index, value in controls:
            working = args.copy()
            working[index] = value
            try:
                verify(*working)
            except ValueError:
                continue
            raise ValueError("accepted a foreign or malformed receipt")
        print(d.name, len(controls), "negative receipts rejected")
    print(
        len(pins),
        "deployments",
        len(identities),
        "distinct addresses including seed accounts",
    )


def run(cmd, args):
    folders = [d for _, _, d in cases()]
    check(not args)
    if cmd == "rebuild":
        with ThreadPoolExecutor(2) as pool:
            print(json.dumps(list(pool.map(rebuild, folders)), indent=2))
    elif cmd == "compare":
        compare(folders)
        consumers(folders)
    elif cmd in ("packet", "operators"):
        export(cmd)
    elif cmd in ("economics", "observatory"):
        from economics21 import evaluate

        rows = {d.name: evaluate(d) for d in folders}
        if cmd == "economics":
            print(json.dumps(rows, indent=2, sort_keys=True))
        else:
            observatory(rows, folders)
    else:
        raise ValueError(cmd)


def audit_file(d):
    return d / ("corrected.json" if (d / "corrected.json").exists() else "audit.json")


def consumers(folders):
    out = verify_products([get(audit_file(d)) for d in folders])
    print(out["batches"], "Go product batches", out["rejected"], "tamper rejections")


def verify_products(reports):
    from copy import deepcopy

    rows = []
    want = []
    for data in reports:
        b = {k: data[k] for k in ("jobs", "products", "operatorFees")}
        rows.append(b)
        want.append("true")
        if not b["products"]:
            continue
        pid = b["products"][0]["product"]
        idx = next(i for i, j in enumerate(b["jobs"]) if j["id"] == pid)
        for field, value in [
            ("owner", ZERO),
            ("a", 9),
            ("parent", ZERO),
            ("result", 0),
            ("generation", 0),
            ("price", 0),
            ("expires", 1),
        ]:
            bad = deepcopy(b)
            bad["jobs"][idx][field] = value
            rows.append(bad)
        for field, value in [
            ("offcut", -1),
            ("kerf", 0),
            ("raster", "00"),
            ("product", ZERO),
        ]:
            bad = deepcopy(b)
            bad["products"][0][field] = value
            rows.append(bad)
        jobs = b["jobs"]
        rows.extend(
            [
                dict(b, jobs=jobs[:idx] + jobs[idx + 1 :]),
                dict(b, jobs=jobs[::-1]),
                dict(b, jobs=jobs + jobs[idx : idx + 1]),
                dict(b, operatorFees=0),
            ]
        )
        want += ["false"] * 15
    ans = sp.run(
        ["go", "run", HERE / "consumer.go"],
        input=json.dumps(rows),
        text=True,
        check=True,
        capture_output=True,
        timeout=150,
        env=dict(
            os.environ,
            GOWORK="off",
            GOPROXY="off",
            GOTOOLCHAIN="local",
            GOFLAGS="",
            CGO_ENABLED="0",
        ),
    )
    check(ans.stdout.splitlines() == want, "Go product verification")
    return dict(batches=len(reports), rejected=want.count("false"))


def export(cmd):
    dest = R / cmd
    dest.mkdir()
    paths = (
        [
            "spec.json",
            "vectors.json",
            "README.md",
            "CONTINUITY.md",
            "continuity-plan.json",
            "consumer.go",
            "workshop/Move.toml",
            "workshop/sources/industry.move",
            "terms.py",
            "ledger21.py",
            "portable.py",
            "plan.json",
        ]
        if cmd == "packet"
        else ["OPERATORS.md", "readiness.py", "spec.json", "boundary.json"]
    )
    if cmd == "packet":
        shutil.copyfile(HERE.parent / "stranger/packet/PROOFS.md", dest / "PROOFS.md")
    for rel in paths:
        out = dest / rel
        out.parent.mkdir(exist_ok=True, parents=True)
        source_path = (
            HERE.parent / "stranger" / rel if rel == "portable.py" else HERE / rel
        )
        shutil.copyfile(source_path, out)
    manifest = dest / "SHA256SUMS"
    with manifest.open("x") as f:
        for p in sorted(dest.rglob("*")):
            if p.is_file() and p != manifest:
                print(digest(p) + "  " + str(p.relative_to(dest)), file=f)
    print(cmd, digest(manifest))


def observatory(rows, folders):
    def block(o):
        return "<pre>" + escape(json.dumps(o, indent=2, sort_keys=True)) + "</pre>"

    html = [
        """<!doctype html><html lang=en><meta charset=utf-8>
    <meta name=viewport content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>Genesis XXI • production records</title>
    <style>body{max-width:62rem;margin:3rem auto;padding:0 1rem;background:#101e29;color:#ecf4f8;font:16px/1.6 system-ui}a{color:#76ebd8;margin-right:.75rem}summary{cursor:pointer;font-weight:bold}details{border-top:1px solid #436076;padding:1rem 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#182e3e;padding:1rem}h2{color:#ffcc83}code{overflow-wrap:anywhere}nav{position:sticky;top:0;padding:1rem 0;background:#101e29}</style>
    <h1>Inside the workshop</h1><p>Private test octas • select a product for custody, invoices and native proofs. Commercial trials, endurance and forced loss are separate. Off-chain decisions come from local journals. Check the manifest and replay before relying on this index.</p>"""
    ]
    html.append(
        "<nav>"
        + "".join(f'<a href="#{d.name}">{d.name}</a>' for d in folders)
        + "</nav>"
    )
    for d in folders:
        root = runpath(d)
        prefix = str(root.relative_to(R))
        a = get(root / "anchor.json")["addresses"]
        names = {v: k for k, v in a.items()}
        data = get(audit_file(d))
        tx = get(root / "verified-users.json")
        stats = rows[d.name]
        html.append(
            f'<h2 id="{d.name}">{d.name}</h2><p>{data["paid"]} payments · {data["refunds"]} refunds · {stats["useful"]} useful units from {stats["barInput"]} input</p>'
        )
        html.append(
            f'<a href="{prefix}/anchor.json">Anchor</a><a href="{prefix}/verified-users.json">Transactions</a><a href="{prefix}/final.json">Closing state</a>'
        )
        if (root / "loss.json").exists():
            html.append(
                "<h3>Induced interruption</h3>"
                + block(get(root / "loss.json"))
                + block(get(root / "quorum.json"))
            )
        for p in data["products"]:
            owner = names[p["owner"]]
            html.append(
                f'<details><summary>{owner} · shift {int(p["lot"])} · {int(p["useful"])} useful units · {escape(p["product"][:12])}</summary>'
            )
            html.append(
                block(
                    [
                        r
                        for r in data["choices"]
                        if r["customer"] == owner and r["need"]["lot"] == p["lot"]
                    ]
                )
            )
            chain = [
                j
                for j in data["jobs"]
                if j["owner"] == p["owner"] and j["lot"] == p["lot"]
            ]
            for j in chain:
                supplier = names[j["supplier"]]
                stage = ["", "Cut", "Finish", "Assemble"][j["stage"]]
                state = "Paid" if j["state"] == 4 else "Refunded"
                html.append(
                    f'<h3>{stage} · {names[j["root"]]} → {supplier} · {state}</h3><a href="{prefix}/{supplier}-business.ndjson">Supplier journal</a>'
                )
                for t in tx:
                    if (
                        t["function"]
                        in ("order", "refund", "deliver", "consume", "resolve", "hold")
                        and t["args"][1] == "20" + j["id"]
                    ):
                        h = t["hash"][2:]
                        check(len(bytes.fromhex(h)) == 32 and len(h) == 64)
                        html.append(
                            f'<a href="{prefix}/proofs/{h}.bcs">{t["function"]} #{int(t["version"])}</a>'
                        )
                html.append(block(j))
            html.append("<h3>Consumed raster</h3>" + block(p) + "</details>")
        for title, record in [
            ("Orders and refusals", data["choices"]),
            ("Balances, authority and costs", stats),
            (
                "Receipt coverage",
                dict(payments=data["proceeds"], controls=data["controls"]),
            ),
        ]:
            html.append(
                "<details><summary>"
                + title
                + "</summary>"
                + block(record)
                + "</details>"
            )
    with (R / "observatory.html").open("x") as f:
        f.write("\n".join(html) + "</html>")
    print(R / "observatory.html")
