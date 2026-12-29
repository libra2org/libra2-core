"""ALink 0.2.0 MCP bridge. Mount only the separate proposal credential."""
import argparse
from pathlib import Path
import sys

from alink.v2 import Client, VERSION, http_send
from mcp_bridge import Bridge, STRING, TOOLS, serve

PROPOSALS = {
    **TOOLS,
    "alink_market": ("service.discover", "List available providers.", {"category": STRING}),
    "alink_quote": ("service.quote", "Request a quote. Never authorizes a purchase.",
                    {"offer_id": STRING, "request_id": STRING, "task": STRING}),
    "alink_prepare": ("intent.prepare", "Inspect a proposed quote, without committing funds.",
                      {"quote_id": STRING}),
}


class Proposals:
    def __init__(self, key, deployment, port):
        self.client = Client("planner", key, deployment, http_send(port))

    def call(self, method, args):
        if method == "service.quote":
            args = {"offer_id": args["offer_id"], "request_id": args["request_id"],
                    "job": {"task": args["task"]}}
        return self.client.call(method, args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--deployment", required=True)
    parser.add_argument("--port", type=int, required=True)
    options = parser.parse_args()
    app = Proposals(options.key, options.deployment, options.port)
    serve(Bridge(app, tools=PROPOSALS, version=VERSION), sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    main()
