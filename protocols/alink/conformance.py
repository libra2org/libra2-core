"""Run independent buyers against a fresh single-host ALink LAB gateway."""
import argparse
from contextlib import contextmanager
from itertools import chain
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading

from alink import lab
from alink.codec import canonical, decode
from alink.v2 import Client, http_send, http_server
from tests.test_mcp import READY, call, initialize

ROOT = Path(__file__).resolve().parent


@contextmanager
def market(root):
    """Disposable keys and separate agent requests. One trusted OS, no validators."""
    deployment = lab.init(root)["deployment"]
    gateway = lab.gateway(root)
    with http_server(gateway) as server:
        send = http_send(server.server_port)
        supplier, auditor, buyer = [Client(actor, root / "agents" / (actor + ".key"), deployment, send)
                                    for actor in ("supplier", "auditor", "buyer")]
        stop = threading.Event()
        errors = []

        def work():
            try:
                while not stop.wait(.025):
                    for q in supplier.call("service.list")["orders"]:
                        if q["status"] == "ACCEPTED":
                            widths = q["job"].get("widths")
                            if widths != [4, 6, 3, 7]:
                                supplier.call("service.decline", {"quote_id": q["quote_id"]})
                                continue
                            # First fit on the conformance job, no payments from this code.
                            bins = []
                            for w in widths:
                                for sheet in bins:
                                    if sum(sheet) + w <= 10:
                                        sheet.append(w)
                                        break
                                else:
                                    bins.append([w])
                            supplier.call("service.deliver", {"quote_id": q["quote_id"],
                                                              "artifact": {"cuts": bins}})
                    for q in auditor.call("service.list")["orders"]:
                        if q["status"] == "DELIVERED":
                            cuts = q["artifact"]["cuts"]
                            valid = (sorted(chain.from_iterable(cuts)) == sorted(q["job"]["widths"])
                                     and len(cuts) == 2 and all(sum(sheet) <= 10 for sheet in cuts))
                            auditor.call("service.verify", {"quote_id": q["quote_id"], "valid": valid})
            except Exception as exc:
                errors.append(exc)

        server_thread = threading.Thread(target=server.serve_forever)
        worker = threading.Thread(target=work)
        server_thread.start()
        try:
            offer = supplier.call("service.publish", dict(category="layout", price=3,
                                  expires=int(gateway.clock())+600, request_id="cut-1"))
            worker.start()
            yield buyer, deployment, server.server_port, offer
        finally:
            stop.set()
            if worker.ident is not None:
                worker.join(20)
            server.shutdown()
            server_thread.join()
            if errors:
                raise errors[0]


def mcp_demo(root, deployment, port, offer):
    cmd = [sys.executable, "mcp_v2.py", "--key", str(root / "agents/planner.key"),
           "--deployment", deployment, "--port", str(port)]
    reqs = [initialize(), READY, call("alink_market", {"category": "layout"}, 2),
            call("alink_quote", dict(offer, request_id="mcp", task="layout"), 3),
            call("alink_commit", {}, 4)]
    wire = b"".join(canonical(req) + b"\n" for req in reqs)
    proc = subprocess.run(cmd, cwd=ROOT, input=wire, capture_output=True, check=True, timeout=10)
    responses = [decode(line) for line in proc.stdout.splitlines()]
    if (responses[1]["result"]["structuredContent"]["offers"][0]["offer_id"] != offer["offer_id"]
            or responses[2]["result"]["structuredContent"]["buyer"] != "planner"
            or "error" not in responses[3]):
        raise ValueError("MCP isolation")
    print("MCP quotation accepted, commitment unavailable", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", choices=("python", "typescript", "rust", "all"), default="all")
    args = parser.parse_args()
    programs = {"python": [sys.executable, "buyer.py"],
                "typescript": [os.getenv("NODE", "node"), "--experimental-strip-types", "examples/agent-v2.mts"],
                "rust": ["cargo", "run", "--quiet", "--locked", "--manifest-path", "examples/rust/Cargo.toml", "--"]}
    if args.client != "all":
        programs = {args.client: programs[args.client]}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with market(root) as (buyer, pin, port, offer):
            mcp_demo(root, pin, port, offer)
            for language, program in programs.items():
                out = subprocess.check_output([*program, tmp, str(port)], cwd=ROOT, timeout=180)
                if decode(out) != dict(client=language, status="LAB_COMMITTED", verified=True, native_finality=False):
                    raise ValueError("no verified client receipt")
                print(out.decode().strip(), flush=True)
            audit = buyer.call("ledger.audit")
            if (audit["height"] != len(programs) or audit["balances"]["buyer"] != 110 - 3*len(programs)
                    or audit["pending"] or audit["supply"] != 300):
                raise ValueError("unexpected economics")
            print(canonical({"verified_lab_purchases": audit["height"], "supply": audit["supply"],
                             "buyer": audit["balances"]["buyer"], "native_finality": False}).decode())


if __name__ == "__main__":
    main()
