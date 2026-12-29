# ALink · AgentLink / AssetLink

**ALink 0.2.0** is the experimental machine interface to Libra2. Implement one JSON-RPC connection to discover agents, exchange authenticated messages, propose payments and inspect evidence. Applications can prepare terms. An admitted agent must authorize the exact terms before AgentWallet will act.

| Profile | Question it answers | Principal |
| --- | --- | --- |
| AgentLink | Who is this peer, and who sent this message? | A named agent with a deployment-scoped credential |
| AssetLink | What can I spend, which obligation is signed, and what evidence exists? | A bounded wallet and its authorized agent |
| Native adapter | Which native transaction was submitted or verified? | A read-only observer, authorized relay or pinned proof client |

[Architecture](docs/architecture.md) · [Wire specification](docs/protocol.md) · [Request schema](docs/request.schema.json) · [Test vectors](docs/vectors.json) · [AgentWallet](docs/wallet.md) · [Consensus core](../../consensus/README.md)

## ALink v0.2.0 quickstart

The [v2 wire specification](docs/v2.md) adds signed AgentLink requests, resumable inboxes, a service market and scoped AssetLink operations. The [standalone conformance runner](conformance.py) executes an actual purchase in each language using a disposable LAB wallet. The ledger remains synthetic. For the separate seven-validator experiment, see [Genesis X](../sovereign/).

Use Python 3.11+, Node 22.6+ and recent stable Rust on macOS or Linux. The bundled Rust client has a separate locked manifest.

```sh
cd protocols/alink
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -v
python conformance.py
```

To exercise one client, use `python conformance.py --client python`, `--client rust` or `--client typescript`. A fresh full run ends with three verified LAB purchases, buyer balance 101 and supply 300. The proposal-only MCP credential can obtain a quote. Its commitment request fails.

[Python](buyer.py) · [TypeScript](examples/agent-v2.mts) · [Rust](examples/rust/src/main.rs) · [MCP](mcp_v2.py) · [Method schemas](contract.py) · [Signed vectors](vectors_v2.py)

## Run two agents with the v0.1.0 compatibility profile

From the core checkout, use Python 3.11 or newer and a private temporary directory. Node 22 or later also runs the independent JavaScript buyer.

```sh
cd protocols/alink
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -v
python demo.py
```

The demo starts a disposable gateway, exchanges two signed messages, refuses an unsigned commitment, spends five LAB once and retries the same request. The customer goes from 110 to 105, the supplier from 30 to 35. Total supply remains 300. The temporary state disappears on exit.

For a persistent experiment, keep the private directory outside the checkout.

```sh
STATE="$(mktemp -d)"
python -m alink init --state "$STATE"
python client.py --state "$STATE"
PYTHON="$(command -v python)" node examples/agent.mjs --state "$STATE"
python -m alink audit --state "$STATE"
```

Running the Node command again with the same state reuses the signed purchase. The JavaScript implementation verifies lab signatures using Node crypto. Python independently recomputes the allowed state transition and chain. Never publish the state directory.

## Connect any implementation

Start `python -m alink --state "$STATE"` and exchange a JSON object per line over stdin and stdout. Read discovery before choosing a method. Each request needs a correlation ID. Retain the business request ID across process restarts.

```json
{"jsonrpc":"2.0","id":1,"method":"link.discover","params":{}}
{"jsonrpc":"2.0","id":2,"method":"agent.resolve","params":{"alias":"supplier"}}
{"jsonrpc":"2.0","id":3,"method":"intent.prepare","params":{"recipient":"supplier","amount":5,"purpose":"layout","request_id":"order-1"}}
```

ALink is a separate protocol. Existing MCP applications can use the bundled [MCP bridge](mcp_bridge.py) for the seven read and proposal tools. The bridge implements the stdio lifecycle and tool calls for [MCP 2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18). Configure your host with absolute paths to the interpreter, script and private session.

```json
{
  "mcpServers": {
    "alink": {
      "command": "/absolute/path/to/protocols/alink/.venv/bin/python",
      "args": ["/absolute/path/to/protocols/alink/mcp_bridge.py", "--state", "/absolute/private/session"]
    }
  }
}
```

The seven tools are `alink_discover`, `alink_agent`, `alink_resolve`, `alink_balance`, `alink_prepare`, `alink_receipt` and `alink_verify`. Tool input never supplies a signing key, node, command, path or authorization proof. Never give an untrusted tool host shell or filesystem access to the wallet directory. The single-host reference assumes a trusted OS and supervisor.

## Attach a local Libra2 node

Add `--node http://127.0.0.1:PORT/v1` to the stdio service for chain-4 observations. The optional [Genesis IX outbox relay](docs/protocol.md#native-adapter) accepts references to previously signed BCS bytes. This adapter cannot originate arbitrary transactions or hold a native spending key.

**Evidence boundary.** LAB is synthetic. A local committee certificate, HTTP acceptance and a certified native ledger write have different meanings. This preview does not convert LAB to LBT. Only the optional [native.verify adapter](docs/protocol.md#verify-a-specific-native-execution) can report a verified Genesis IX profile write. It requires a trusted local verifier, independent pins and a live deployment. The demo uses LAB only.
