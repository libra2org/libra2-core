"""MCP stdio adapter. It does not load operator configuration or contact any service."""

from protocol import *


def handle(packet):
    require(packet["jsonrpc"] == "2.0")
    name = packet["method"]
    if name == "notifications/initialized":
        return None
    reply = dict(jsonrpc="2.0", id=packet["id"])
    if name == "initialize":
        result = dict(
            protocolVersion="2025-03-26",
            serverInfo=dict(name="libra2-lot-proposals", version=VERSION),
            capabilities={"tools": {}},
        )
    elif name == "tools/list":
        result = dict(
            tools=[
                dict(
                    name="lot_proposal",
                    description="Validate an unsigned ALink request proposal. No execution authority.",
                    inputSchema=dict(
                        type="object",
                        properties=dict(
                            method=dict(type="string", enum=list(METHODS)),
                            params=dict(type="object"),
                        ),
                        required=["method", "params"],
                        additionalProperties=False,
                    ),
                )
            ]
        )
    elif name == "tools/call":
        p = packet["params"]
        require(p["name"] == "lot_proposal")
        body = p["arguments"]
        require(set(body) == {"method", "params"})
        proposal = mcp(body["method"], body["params"])
        result = dict(content=[dict(type="text", text=encode(proposal).decode())])
    else:
        return dict(reply, error=dict(code=-32601, message="unknown method"))
    return dict(reply, result=result)


if __name__ == "__main__":
    while line := sys.stdin.buffer.readline(65537):
        if len(line) > 65536:
            break
        packet = None
        try:
            packet = json.loads(line)
            reply = handle(packet)
        except (ValueError, KeyError, TypeError, RecursionError):
            reply = dict(
                jsonrpc="2.0",
                id=packet.get("id") if type(packet) is dict else None,
                error=dict(code=-32602, message="invalid proposal"),
            )
        if reply:
            print(json.dumps(reply), flush=True)
