"""Offline public packet, private evidence projections and an explicit run seal."""

from pathlib import Path
from collections import Counter
import hashlib, html, json, os, sys, shutil
from channel import load, save, require

R = Path(os.environ["R"])
HERE = Path(__file__).resolve().parent


def manifest(d):
    out = {}
    for f in sorted(d.rglob("*")):
        require(not f.is_symlink())
        if f.is_file() and f != d / "checksums.sha256":
            require(
                f.stat().st_nlink == 1
                and f.name
                not in {"keys", "secret", "wallet.json", "intro.json", "local.json"}
                and f.suffix not in (".pem", ".key")
            )
            relative = f.relative_to(d).as_posix()
            require("\n" not in relative and "\r" not in relative)
            with f.open("rb") as stream:
                out[relative] = hashlib.file_digest(stream, "sha256").hexdigest()
    require(out)
    return "".join(v + "  " + k + "\n" for k, v in out.items())


def campaigns():
    for f in sorted(R.rglob("anchor.json")):
        d = f.parent
        a = load(f)
        if not (d / "audit.json").exists():
            yield dict(
                path=str(d.relative_to(R)), kind=a["kind"], status="INCONCLUSIVE"
            )
            continue
        report = load(d / "audit.json")
        decisions = []
        for log in d.glob("*-record.ndjson"):
            for line in log.read_text().splitlines():
                x = json.loads(line)
                if x["event"] == "decision":
                    decisions.append(x)
        yield dict(
            path=str(d.relative_to(R)),
            kind=a["kind"],
            pin=a["pin"],
            status="reconstructed",
            members=report["members"],
            paid=report["paid"],
            gas=report["gas"],
            gross=report["gross"],
            fees=report["fees"],
            escrow=report["escrow"],
            independent=report["independent"],
            opportunities=len(decisions),
            declined=sum(x["eligible"] == 0 for x in decisions),
            quorum=(d / "quorum.json").exists(),
        )


def dashboard():
    def esc(x):
        return html.escape(str(x))

    def block(title, x):
        return (
            "<details><summary>"
            + esc(title)
            + "</summary><pre>"
            + esc(json.dumps(x, ensure_ascii=False, indent=2))
            + "</pre></details>"
        )

    rows = list(campaigns())
    s = """<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>Libra2 · The Stranger</title><style>body{max-width:960px;margin:auto;padding:4vw;background:#f4f2e8;color:#132c2a;font:17px/1.5 system-ui}
h1{font:normal clamp(38px,8vw,80px)/1 Georgia;margin:.4em 0}h2{font:normal 31px Georgia;margin-top:2em}summary{cursor:pointer;padding:12px 0;color:#005848;font-weight:bold}details{border-top:1px solid #abc5be}pre{font:14px/1.5 monospace;white-space:pre-wrap;overflow-wrap:anywhere}
small{letter-spacing:.1em}strong{color:#853715}meter{width:50%}</style>
<small>LIBRA2 &nbsp; / &nbsp; GENESIS XIX &nbsp; / &nbsp; PRIVATE STUDY</small><h1>The Stranger</h1>
<p>Did a new supplier choose to return after a first paid job? Inspect each deployment separately. Technical drills, pilots and reproductions are outside commercial estimates.</p><h2>Native orders</h2>"""
    if not rows:
        s += "<p><strong>No reconstructed deployment in this run.</strong></p>"
    for row in rows:
        s += block(
            row["kind"]
            + " · "
            + row["path"]
            + " · "
            + str(row.get("paid", "unknown"))
            + " paid",
            row,
        )
        d = R / row["path"]
        if (d / "audit.json").exists():
            for k, x in load(d / "audit.json")["claims"].items():
                s += block("Order " + k[:16] + " · state " + str(x["state"]), x)
    for name, title in (
        ("outcomes", "Commercial outcomes"),
        ("economics", "Matched simulation"),
        ("intelligence", "Prospective forecasting"),
        ("pooling", "Digital factory"),
        ("replication", "Signed control paths"),
        ("operators", "Operator qualification"),
        ("acceptance", "Evidence matrix"),
    ):
        p = R / (name + ".json")
        if not p.is_file():
            continue
        x = load(p)
        s += "<h2>" + title + "</h2>"
        for k, v in x.items():
            s += block(k, v)
    s += "<p>Offline snapshot. Payment amounts are deployment-local. Forecasts and simulations do not certify a payment.</p></html>"
    (R / "observatory.html").write_text(s)


def main(action, *args):
    if action == "packet":
        dest = R / "packet"
        shutil.copytree(HERE / "packet", dest)
        (R / "packet.sha256").write_text(manifest(dest))
    elif action == "preregister":
        with (R / "prereg.json").open("xb") as f:
            f.write((HERE / "prereg.json").read_bytes())
    elif action == "missing":
        save(
            R / ("missing-" + args[0] + "-" + args[1] + ".json"),
            dict(
                status="BLOCKED",
                reason="separately built client and reviewed digest required",
            ),
        )
    elif action == "operators":
        save(
            R / "operators.json",
            dict(
                local="single host under common administration",
                external="BLOCKED",
                hardware="BLOCKED",
                required=[
                    "separate operators and key custody",
                    "mutually authenticated introductions",
                    "independent recovery and evidence stores",
                    "distinct hardware and administration",
                    "isolated private network authorization",
                ],
            ),
        )
    elif action == "observatory":
        dashboard()
    elif action == "receipt":
        import portable
        from reconcile import decode

        require(len(args) == 3, "receipt DEPLOYMENT HASH PUBLISHER")
        d = (R / args[0]).resolve()
        require(
            d.is_relative_to(R.resolve())
            and len(args[1]) == 64
            and bytes.fromhex(args[1]).hex() == args[1]
        )
        c = load(d / "anchor.json")
        require(c["publisher"] == args[2])
        raw = (d / "proofs" / (args[1] + ".bcs")).read_bytes()
        p = portable.verify(
            raw,
            c["waypoint"],
            args[1],
            c["pin"],
            args[2],
            os.environ["V"] + "/blst.dylib",
        )
        p["market"] = decode(p["market"])
        print(json.dumps(p))
    elif action in ("seal", "checksums"):
        target = R / "checksums.sha256"
        if action == "seal":
            require(
                (R / "observatory.html").is_file() and (R / "prereg.json").is_file()
            )
            contents = manifest(R)
            with target.open("x") as f:
                f.write(contents)
        require(target.read_text() == manifest(R))
        print(hashlib.sha256(target.read_bytes()).hexdigest())
    else:
        view = list(campaigns())
        if action != "status":
            require(view, "No native trial")
        print(
            json.dumps(
                dict(
                    view=action,
                    deployments=view,
                    missing=[x.name for x in R.glob("missing-*.json")],
                    performance=(
                        load(R / "performance.json")
                        if (R / "performance.json").is_file()
                        else "NOT_RUN"
                    ),
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    main(*sys.argv[1:])
