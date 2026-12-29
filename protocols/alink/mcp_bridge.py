"""ALink's proposal-only MCP stdio bridge (protocol revision 2025-06-18).

The trusted caller selects the state directory at process startup. Tool arguments
cannot select an identity, relay, profile, RPC method, or credential.
"""

import argparse
import json
import sys
from pathlib import Path

from alink.service import RpcError, Service

PROTOCOL = "2025-06-18"
MAX_LINE = 65_536
STRING = {"type": "string", "minLength": 1, "maxLength": 128}
RECEIPT = {"intent_id": STRING}

# Fixed method mapping. Never populate this from a peer's discovery response.
TOOLS = {
    "alink_discover": ("link.discover", "Read ALink capabilities. This bridge only exposes listed tools.", {}),
    "alink_agent": ("agent.describe", "Describe the local AgentLink identity.", {}),
    "alink_balance": ("wallet.balance", "Read the AssetLink wallet balance.", {}),
    "alink_resolve": ("agent.resolve", "Resolve a registered agent alias.", {"alias": STRING}),
    "alink_receipt": ("receipt.get", "Look up an existing receipt by intent ID.", RECEIPT),
    "alink_verify": ("receipt.verify", "Verify an existing receipt under the advertised profile.", RECEIPT),
    "alink_prepare": (
        "intent.prepare",
        "Record a proposed payment in integer units. Reuse request_id on retry. No commitment or transfer.",
        {"recipient": STRING, "amount": {"type": "integer", "minimum": 1},
         "purpose": STRING, "request_id": STRING},
    ),
}


def tool_list(tools=TOOLS):
    return {"tools": [
        {"name": name, "description": description,
         "inputSchema": {"type": "object", "properties": fields,
                         "required": list(fields), "additionalProperties": False},
         "annotations": {"readOnlyHint": method not in ("intent.prepare", "service.quote")}}
        for name, (method, description, fields) in tools.items()
    ]}


def matches(args, fields):
    if type(args) is not dict or args.keys() != fields.keys():
        return False
    for key, spec in fields.items():
        v = args[key]
        if spec["type"] == "integer":
            if type(v) is not int or v < spec["minimum"]:
                return False
        elif type(v) is not str or not spec["minLength"] <= len(v) <= spec["maxLength"]:
            return False
    return True


def encode(value):
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


def failure(rid, code, message):
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def unique_keys(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate field")
    return data


def reject_constant(_):
    raise ValueError("nonfinite number")


class Bridge:
    def __init__(self, service, *, tools=TOOLS, version="0.1.0"):
        self.tools, self.version = tools, version
        self.service = service
        self.phase = "new"

    def handle(self, req):
        if (type(req) is not dict or req.get("jsonrpc") != "2.0"
                or type(req.get("method")) is not str
                or req.keys() - {"jsonrpc", "method", "params", "id"}):
            return failure(None, -32600, "Invalid request")
        method, params = req["method"], req.get("params", {})
        if "id" not in req:
            if (method == "notifications/initialized" and self.phase == "init"
                    and type(params) is dict and not params.keys() - {"_meta"}):
                self.phase = "ready"
            return None
        rid = req["id"]
        if type(rid) not in (int, str):
            return failure(None, -32600, "Invalid request id")
        bad = failure(rid, -32602, "Invalid parameters")
        if type(params) is not dict or type(params.get("_meta", {})) is not dict:
            return bad
        params = {k: v for k, v in params.items() if k != "_meta"}
        if method == "ping":
            if params:
                return bad
            result = {}
        elif method == "initialize":
            if self.phase != "new":
                return failure(rid, -32600, "Session already initialized")
            info = params.get("clientInfo")
            if (type(params.get("protocolVersion")) is not str
                    or type(params.get("capabilities")) is not dict
                    or type(info) is not dict
                    or any(type(info.get(k)) is not str for k in ("name", "version"))):
                return bad
            self.phase = "init"
            result = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                      "serverInfo": {"name": "alink", "version": self.version}}
        elif self.phase != "ready":
            return failure(rid, -32002, "Handshake incomplete")
        elif method == "tools/list":
            if params:
                return bad
            result = tool_list(self.tools)
        elif method == "tools/call":
            name = params.get("name")
            if type(name) is not str or name not in self.tools or params.keys() - {"name", "arguments"}:
                return bad
            op, _, fields = self.tools[name]
            args = params.get("arguments", {})
            if not matches(args, fields):
                return bad
            try:
                data = self.service.call(op, args)
            except RpcError as exc:
                result = {"isError": True, "content": [{"type": "text",
                          "text": encode({"code": exc.code, "message": exc.message})}]}
            else:
                result = {"isError": False, "structuredContent": data,
                          "content": [{"type": "text", "text": encode(data)}]}
        else:
            return failure(rid, -32601, "Method unavailable")
        return {"jsonrpc": "2.0", "id": rid, "result": result}


def serve(bridge, source, sink):
    while line := source.readline(MAX_LINE + 1):
        if len(line) > MAX_LINE:
            while line and not line.endswith(b"\n"):
                line = source.readline(MAX_LINE + 1)
            response = failure(None, -32600, "Request too large")
        else:
            try:
                req = json.loads(line.decode("utf-8"), object_pairs_hook=unique_keys,
                                 parse_constant=reject_constant)
                # JSON escapes can encode unpaired surrogates, invalid in UTF-8.
                json.dumps(req, ensure_ascii=False, allow_nan=False).encode("utf-8")
            except (ValueError, RecursionError):
                response = failure(None, -32700, "Parse error")
            else:
                try:
                    response = bridge.handle(req)
                except Exception:
                    response = failure(req.get("id") if type(req) is dict else None,
                                       -32603, "Internal error")
        if response is not None:
            sink.write((encode(response) + "\n").encode("utf-8"))
            sink.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", required=True, type=Path)
    args = parser.parse_args()
    serve(Bridge(Service(args.state)), sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    main()
