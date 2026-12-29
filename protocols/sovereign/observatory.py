# Copyright (c) 2026 Libra2 Contributors
# SPDX-License-Identifier: Apache-2.0
"""Build a portable read-only view of selected Genesis X laboratory evidence."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat
import tempfile
import time

MODES = "native reputation rotation fixed adaptive explore inverted".split()
ASSET = "0x1::libra2_coin::Libra2Coin"
HASH = r"(?:0x)?[0-9a-f]{64}"
TRIAL = "block seconds tps gas lock inclusion p50 p95 p99 completed common conflicts timeouts cpu shortened hhi"
PUBLIC = "epoch version count provider gas amount principal verification coordination chain_id generation sequence gas_used storage_fee storage_refund ledger_version before balance inclusion proof_time lock provider_after verifier_after coordinator_after"
WALLET = "generation balance reserved available gas spent minimum_reserve fee_budget_remaining max_exposure per_operation delegation_depth authorizations"


def read(path, fallback=None):
    """A report directory is not a web root. Never follow links or read raw logs."""
    try:
        if path.is_symlink() or not stat.S_ISREG(path.stat().st_mode):
            return fallback
        with path.open("rb") as source:
            buf = source.read(8_000_001)
        if len(buf) <= 8_000_000:
            return json.loads(buf)
    except (ValueError, OSError, RecursionError):
        pass
    return fallback


def number(x):
    return type(x) in (int, float) and abs(x) < 2**53 and math.isfinite(x)


def fields(obj, keys):
    return {k: obj[k] for k in keys.split() if number(obj.get(k))}


def token(x, pattern):
    return x if isinstance(x, str) and re.fullmatch(pattern, x) else None


def array(x, n):
    return x if isinstance(x, list) and len(x) == n and all(map(number, x)) else None


def event(x):
    name = token(x.get("event"),
                 r"started|stopped|committee|network|boundary|restart|discovered|accepted|verified|reserved|"
                 r"lost acknowledgement|planner vanished|replacement|payment|applied|rejected|quorum restored|"
                 r"unsent|pending|quarantined|expired|duplicate rejected|historical receipt")
    if not name or not number(x.get("seconds")):
        return {}
    out = dict(event=name, **fields(x, "seconds connected epoch code version count amount gas provider price principal reserved balance available"))
    if isinstance(x.get("prices"), dict):
        out["prices"] = fields(x["prices"], "B C")
    for key in ("verifier", "reader", "provider", "planner"):
        if token(x.get(key), "[A-G]"):
            out[key] = x[key]
    if token(x.get("field"), "price|provider|category"):
        out["field"] = x["field"]
    for key in ("versions", "before", "after", "latest"):
        if array(x.get(key), 7):
            out[key] = x[key]
    for key in ("id", "tx_hash", "block_id"):
        if token(x.get(key), HASH):
            out[key] = x[key]
    if token(x.get("process"), r"v[0-6]|[A-G]|(?:owner|agent)[0-9]|planner|gateway|wallet|replacement|provider|verifier|recovery|consumer"):
        out["process"] = x["process"]
    if x.get("service") in ("layout", "data", "audit"):
        out["service"] = x["service"]
    return out


def receipt(x):
    if x.get("asset") != ASSET or x.get("chain_id") != 4:
        return {}
    out = fields(x, PUBLIC)
    for k in ("id", "tx_hash", "ledger_root", "write_hash", "permit_digest", "artifact", "block_id"):
        if token(x.get(k), HASH):
            out[k] = x[k]
    out["status"] = token(x.get("status"), "[A-Z_]{3,18}") or "UNKNOWN"
    out["service"] = token(x.get("service"), "layout|data|audit")
    out["success"] = x.get("success") is True
    return out if "id" in out and "tx_hash" in out else {}


def wallet(x):
    if not isinstance(x, dict) or x.get("asset") != ASSET or "records" in x:
        return {}
    out = fields(x, WALLET)
    out["state"] = token(x.get("state"), "ACTIVE|REVOKED|RETIRED")
    if isinstance(x.get("pending"), list):
        out["pending"] = len(x["pending"])
    return out


def consensus(x):
    # Process IDs identify telemetry reporters. Rank indexes belong to the
    # on-chain seat list. Avoid assuming these use the same permutation.
    out = fields(x, "common conflicts")
    out["rounds"], out["epochs"], out["polls"] = [], {}, []
    for row in x.get("rounds", [])[:10000]:
        pair = fields(row, "epoch round")
        if len(pair) != 2:
            continue
        observed = {}
        for idx, val in row["replicas"].items():
            if token(idx, "[0-6]") and len(val) == 2 and token(val[0], "0x[0-9a-f]{1,64}") and type(val[1]) is bool:
                observed[idx] = ["0x" + val[0][2:].zfill(64), val[1]]
        if observed:
            out["rounds"].append(dict(**pair, replicas=observed))
    for epoch, reports in x.get("snapshots", {}).items():
        if not token(epoch, r"\d{1,12}"):
            continue
        values, costs = [], []
        for idx, report in reports.items():
            seats = re.findall(r"\b[0-9a-f]{64}\b", report["seats"])
            if not token(idx, "[0-6]") or len(set(seats)) != 7 or len(seats) != 7:
                continue
            sample, rank = report.get("sample", []), report.get("rank", [])
            if len(sample) != 7 or not all(array(pair, 2) for pair in sample) or sorted(rank) != list(range(7)):
                continue
            values.append(dict(seats=seats, sample=sample, rank=rank, **fields(report, "checkpoint")))
            if number(report.get("inference_us")):
                costs.append(report["inference_us"])
        if values:
            out["epochs"][epoch] = dict(**values[0], count=len(values), consistent=all(v == values[0] for v in values), inference=costs)
    for row in x.get("pulls", [])[:10000]:
        if len(row) == 5 and array(row[:4], 4) and type(row[4]) is bool:
            out["polls"].append(row)
    return out


def benchmark(root):
    raw = read(root / "benchmark.json", {})
    if not isinstance(raw, dict) or raw.get("kind") != "simulation":
        return {}
    out = dict(**fields(raw, "histories demands seed"), economy={}, consensus={})
    for mode in MODES:
        row = raw.get("consensus", {}).get(mode)
        if isinstance(row, dict):
            out["consensus"][mode] = fields(
                row, "tps p50 p95 p99 failed_rounds hhi max_gap messages recovery_ms cost inclusion_gap"
            )
    for mode in "local central replicated ix alink fixed adaptive explore".split():
        row = raw.get("economy", {}).get(mode)
        if isinstance(row, dict):
            out["economy"][mode] = fields(row, "net completed cost") | {"ci": array(row.get("ci"), 2)}
    sensitivity = read(root / "benchmark.sensitivity.json", {})
    if (sensitivity.get("kind") == "simulation" and sensitivity.get("histories") == out.get("histories")
            and sensitivity.get("seed") == out.get("seed")):
        view = sensitivity.get("reuse_setup", {})
        out["retry"] = fields(view.get("means", {}), "replicated alink")
        delta = view.get("alink", {})
        out["retry"].update(fields(delta, "delta"), ci=array(delta.get("ci"), 2))
    return out


def audit(raw):
    if not isinstance(raw, dict) or raw.get("asset") != ASSET:
        return {}
    history = raw.get("history", {})
    out = fields(history, "vault unique_ids")
    gas = array(history.get("gas"), 3)
    if gas:
        out["gas"] = sum(gas)
    out["tips"] = []
    for tip in raw.get("tips", []):
        if token(tip.get("root"), HASH):
            out["tips"].append(dict(**fields(tip, "replica epoch version"), root=tip["root"]))
    out["verified"] = (raw.get("status") == "VERIFIED" and len(out["tips"]) == 7
                       and {t.get("replica") for t in out["tips"]} == set(range(7)))
    return out


def allocation(d):
    report = read(d / "allocation-report.json", {})
    if report.get("payments") != 12 or report.get("consumer_rows") != 6:
        return [], []
    raw = read(d / "allocation.json", {})
    phases, payments = [], []
    names = "fifo early wide narrow last second short learned"
    for row, item in zip(report["rounds"], raw["rounds"]):
        phase = token(row.get("phase"), "online|fallback|restored")
        winner = token(row.get("winner"), names.replace(" ", "|"))
        scores = fields(item["decision"]["scores"], names)
        if not phase or winner not in scores or scores[winner] != row.get("predicted"):
            return [], []
        phases.append(dict(phase=phase, winner=winner, scores=scores,
                           jobs=[job for job in row["jobs"] if token(job, "job[0-9]{1,2}")],
                           **fields(row, "predicted realized_proxy net_proxy gas rejected")))
        payments.extend([item["checkpoint"], item["close"]])
        payments.extend(job["receipt"] for job in item["rows"])
    return phases, payments


def project(d, mode):
    cfg = read(d / "deployment.json", {})
    if cfg.get("anchor", {}).get("chain") != 4:
        return
    logs = read(d / "events.json", [])
    events = list(filter(None, (event(x) for x in logs if isinstance(x, dict))))
    if not events:
        return
    trial = read(d / "trial.json", {})
    result = fields(trial, TRIAL)
    if type(trial.get("failed")) is bool:
        result["failed"] = trial["failed"]
    ctl = read(d / "wallet-checks.json", {})
    phases, payments = allocation(d)
    raw = read(d / "receipts.json", ctl.get("payments", payments))
    receipts = [receipt(x) for x in raw if isinstance(x, dict)]
    return dict(name=d.name, mode=mode, events=events,
                consensus=consensus(read(d / "consensus.json", {})),
                receipts=list(filter(None, receipts)), trial=result,
                phases=phases,
                audit=audit(read(d / "audit.json", read(d / "wallet-audit.json",
                                                     read(d / "allocation-audit.json")))),
                controls=len(ctl["denied"]) if isinstance(ctl.get("denied"), list) else None,
                wallet=wallet(read(d / "wallet.json", ctl.get("local"))))


def collect(root):
    runs, omitted = [], 0
    for d in sorted(root.glob("z-x-*")):
        name = re.fullmatch(r"z-x-([a-z]+)-(\d{1,22})", d.name)
        if not name or name[1] not in MODES or d.is_symlink() or not d.is_dir():
            continue
        try:
            row = project(d, name[1])
            if row:
                runs.append(row)
            else:
                omitted += 1
        except (KeyError, ValueError, TypeError, IndexError, AttributeError):
            omitted += 1
    runs.sort(key=lambda item: int(item["name"].split("-")[-1]), reverse=True)
    try:
        study = benchmark(root)
    except (TypeError, AttributeError):
        study = {}
    return dict(runs=runs, omitted=omitted, benchmark=study)


def encoded(data):
    return json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")


def page(data, live=False):
    source = Path(__file__).with_name("observatory.html").read_text(encoding="utf-8")
    nonce = secrets.token_urlsafe(18) if live else hashlib.sha256(source.encode()).hexdigest()[:32]
    return source.replace("@nonce@", nonce).replace("@connect@", "'self'" if live else "'none'").replace(
        "@live@", "true" if live else "false").replace("@snapshot@", encoded(data)).encode()


def serve(root, duration):
    ticket = "/" + secrets.token_urlsafe(24) + "/"

    class Handler(BaseHTTPRequestHandler):
        timeout = 3

        def log_message(self, *args):
            pass

        def do_GET(self):
            origin = "127.0.0.1:" + str(self.server.server_port)
            if (self.headers.get("Host") != origin or self.path not in (ticket, ticket + "view")
                    or self.headers.get("Origin", "http://" + origin) != "http://" + origin
                    or self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin")):
                self.send_error(404)
                return
            data = collect(root)
            index = self.path == ticket
            body = page(data, True) if index else encoded(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", ("text/html" if index else "application/json") + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}{ticket}", flush=True)
        server.timeout = 0.5
        deadline = time.monotonic() + duration
        while time.monotonic() < deadline:
            server.handle_request()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=os.getenv("R", "."))
    parser.add_argument("--serve", action="store_true", help="also start a private loopback preview")
    parser.add_argument("--duration", type=int, default=300, help="preview duration in seconds (1..3600)")
    args = parser.parse_args()
    if not 1 <= args.duration <= 3600:
        parser.error("duration must be in 1..3600")
    path = Path(args.root).resolve(strict=True)
    os.umask(0o077)
    snapshot = collect(path)
    output = path / "observatory.html"
    if output == Path(__file__).with_name("observatory.html").resolve():
        parser.error("point to a Genesis X evidence directory")
    with tempfile.NamedTemporaryFile(dir=path, delete=False) as f:
        f.write(page(snapshot))
    os.replace(f.name, output)
    print(f"{output}  ({len(snapshot['runs'])} runs)", flush=True)
    if args.serve:
        serve(path, args.duration)
