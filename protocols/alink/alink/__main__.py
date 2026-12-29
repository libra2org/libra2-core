"""ALink newline JSON-RPC. Only the local supervisor chooses the state directory."""
import argparse
import os
from pathlib import Path
import sys

from .codec import canonical, decode
from .service import initialize, Service, RpcError

LIMIT = 65536


def reply(service, line):
    rid = None
    try:
        q = decode(line)
        if (type(q) is not dict or q.keys() - {"jsonrpc", "id", "method", "params"}
                or q.get("jsonrpc") != "2.0" or type(q.get("method")) is not str):
            raise RpcError(-32600, "Invalid request")
        if "id" not in q:
            return None  # Notifications never mutate state.
        if type(q["id"]) not in (int, str):
            raise RpcError(-32600, "Invalid id")
        rid = q["id"]
        res = service.call(q["method"], q.get("params", {}))
        return {"jsonrpc": "2.0", "id": rid, "result": res}
    except (ValueError, RecursionError):
        err = {"code": -32700, "message": "Invalid ALink JSON"}
    except RpcError as exc:
        err = {"code": exc.code, "message": exc.message}
    except Exception:
        err = {"code": -32603, "message": "Internal error"}
    return {"jsonrpc": "2.0", "id": rid, "error": err}


def serve(service, source, sink):
    while chunk := source.readline(LIMIT+1):
        if len(chunk) > LIMIT or not chunk.endswith(b"\n"):
            while chunk and not chunk.endswith(b"\n"):
                chunk = source.readline(LIMIT+1)
            response = reply(service, b"")
        else:
            response = reply(service, chunk)
        if response is not None:
            sink.write(canonical(response) + b"\n")
            sink.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("init", "serve", "audit"), default="serve")
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--node", help="Optional local http://127.0.0.1:PORT/v1")
    parser.add_argument("--outbox", type=Path, help="Key-free copy of approved IX artifacts")
    parser.add_argument("--native-pin", help="Independently provisioned IX deployment digest")
    parser.add_argument("--watch", type=Path, help="Private Genesis IX verifier directory")
    parser.add_argument("--evolution", type=Path, help="Trusted absolute path to the proof binary")
    parser.add_argument("--waypoint", help="Independently pinned Genesis IX waypoint")
    args = parser.parse_args()
    os.umask(0o077)
    if args.action == "init":
        print(canonical(initialize(args.state)).decode())
        return
    relay = None
    verifier = None
    if args.watch or args.evolution or args.waypoint:
        if not (args.watch and args.evolution and args.waypoint and args.native_pin):
            parser.error("verification requires --watch, --evolution, --waypoint and --native-pin")
        from .verifier import ProofClient
        verifier = ProofClient(args.evolution, args.watch, args.native_pin, args.waypoint)
    if args.native_pin and not (verifier or args.outbox):
        parser.error("select an outbox or verifier for this native pin")
    if args.outbox:
        if not (args.outbox and args.native_pin and args.node):
            parser.error("native relay requires --node, --native-pin and --outbox")
        from .relay import Relay
        relay = Relay(args.node, args.outbox, args.native_pin)
    svc = Service(args.state, node=args.node, relay=relay, verifier=verifier)
    if args.action == "audit":
        print(canonical(svc.call("ledger.audit", {})).decode())
        return
    serve(svc, sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    main()
