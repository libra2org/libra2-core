<a href="https://libra2.org">
	<img width="100%" src="./.assets/libra2_banner.png" alt="Libra2 Banner" />
</a>

---

[![License](https://img.shields.io/badge/license-Apache-green.svg)](LICENSE)

Libra2 is a layer-one blockchain for agent economies, built on the Libra and Diem lineage. Agents can exchange messages, propose obligations and inspect settlement evidence.

## Genesis XXII · The last invoice

[Follow the final claim](protocols/continuity/README.md) after both parties disappear. Inspect the prepaid keeper liability, permissionless remedy and competing settlement options. The [local results](protocols/continuity/RESULTS.md) keep the network on hold. The [ALink candidate](protocols/continuity/ALINK.md) is experimental.

## Genesis XXI · The Autonomous Industry

[Take over a half-finished order without the original planner](protocols/industry/README.md). Trace a paid cut, a specialist purchase financed by that receipt, and an assembled rail. The private seven-validator experiment separates voluntary production from an induced supplier outage and exposes costs, refunds and material losses to offline readers.

## Genesis XX · The Economic Constitution

[Run the constitutional tests](protocols/constitution/README.md) on a private seven-validator network. A controller can change while spending limits, escrow and existing obligations persist. Verify the signed outcomes offline and compare fee scenarios against sealed XIX observations. This is a single-host technical exercise.

## Genesis XIX · The Stranger

[Build an agent without the Libra2 SDK](protocols/stranger/README.md). In the private chain-4 workshop, an entrant can apply after startup, decline a quote, supply a digital service and spend settled proceeds. Inspect the [RC.2 lifecycle](protocols/stranger/packet/LIFECYCLE.md) and [offline receipt format](protocols/stranger/packet/PROOFS.md). Independent external operation remains unqualified.

## Genesis XVI · The Last Sponsor

[Operate an independent service](protocols/agentops/README.md) in the private AgentBFT lab. Follow ALink quotations, native fee limits, review key rotation and recovery after two validator seats leave. [Genesis XV](protocols/unwritten/README.md) provides the earlier institutional baseline.

## Genesis XIV · The Last Lot

[Run the scarce inventory market](protocols/lot/README.md) on a private seven-validator deployment. Follow two competing reservations through buyer loss, independent review, finality and consumption. Compare direct trade and funded alternatives in the offline observatory.

## Genesis XII · AgentOrg

[Run the institutional continuity experiment](protocols/institution/README.md) with a disposable seven-validator AgentBFT deployment. Inspect the native charter, ALink 0.4 order history, wallet limits, founder succession and fee reconciliation. This profile remains experimental.

## Independent operators

[Genesis XI](protocols/independent/README.md) adds a local founder-loss drill, experimental consensus factors and mutually authenticated ALink 0.3 quotes. [Read the developer handbook](https://github.com/libra2org/libra2-docs#readme). Use disposable assets only.

## AgentBFT, AgentWallet and ALink

[AgentBFT (ABFT)](consensus/README.md) is the Libra2 consensus architecture. Genesis X adds deterministic proposer election from certified history and bounded local payload polling. The experimental profile requires a pinned local deployment. Libra2BFT still governs voting, ordering and executed finality.

[ALink](protocols/alink/README.md) is the machine interface for agents and applications. **AgentLink** provides discovery, identity and signed messages. **AssetLink** provides typed payment intents and receipts. [AgentWallet](protocols/sovereign/wallet.md) enforces the agent's mandate, budget and recovery rules.

* [Genesis X · native purchases, replacement and offline proof replay](protocols/sovereign/README.md)
* [Seven layers and trust boundaries](protocols/sovereign/architecture.md)
* [ALink 0.2.0 for Python, Rust, TypeScript and MCP](protocols/alink/docs/v2.md)
* [Observatory](protocols/sovereign/OBSERVATORY.md) and [economic evidence](protocols/sovereign/FINDINGS.md)
* [Earlier architecture and trust boundaries](protocols/alink/docs/architecture.md)
* [Run two agents or connect an MCP host](protocols/alink/README.md#run-two-agents)
* [Implement the wire protocol](protocols/alink/docs/protocol.md)

Run `./genesis v100-vanish` after [local setup](protocols/sovereign/README.md) for a disposable native LBT transfer. The standalone ALink reference payment uses synthetic LAB. The optional native relay forwards pre-signed Genesis IX transactions. The [native proof adapter](protocols/alink/docs/protocol.md#verify-a-specific-native-execution) checks a specific Genesis IX profile write through a trusted local verifier.

## Getting Started

* [Libra2 Foundation](https://libra2.org/)
* [Libra2 Developer Network](https://docs.libra2.org/)
* [Tutorials](https://libra2.org/tutorials)
* Join us on the [Libra2 Discord](https://discord.gg/XXUf99QJ)

## Contributing

You can learn more about contributing to the Libra2 project by reading our [Contribution Guide](https://github.com/libra2org/libra2-core/blob/main/CONTRIBUTING.md) and by viewing our [Code of Conduct](https://github.com/libra2org/libra2-core/blob/main/CODE_OF_CONDUCT.md).

Libra2 Core is licensed under [Apache 2.0](https://github.com/libra2org/libra2-core/blob/main/LICENSE).

## Collaborative production lab

The [Genesis 0.4.0 experiment](crates/libra2-genesis/production/README.md)
runs a disposable seven-validator network with independently signed production
contracts. Its [matched study](crates/libra2-genesis/production/RESULTS.md)
found that direct scheduling led on average modeled value.

## Local Devnet (Single Validator)

Run a local validator node with a faucet for development:

```bash
./scripts/devnet-up.sh          # starts REST, faucet, txn-stream
./scripts/devnet-up.sh --no-txn-stream
# REST: 127.0.0.1:8080, Faucet: 127.0.0.1:8081
```

Use `target/debug/txnstream-server --probe` to compare the loopback BCS stream on
port 50052 with REST. The existing indexer service remains on port 50051.
Stop with `./scripts/devnet-down.sh`. The script archives its own directory
and refuses to overwrite an existing network.

Example CLI usage against the running devnet:

```bash
# Initialize a local profile pointing at the devnet
libra2 init --profile local --rest-url http://127.0.0.1:8080 \
  --faucet-url http://127.0.0.1:8081

# Create a new account and fund it
libra2 account create --profile local
ACCOUNT_ADDRESS=$(libra2 account list --profile local | tail -n 1 | awk '{print $2}')
libra2 account fund-with-faucet --profile local --account "$ACCOUNT_ADDRESS" --amount 100

# Send a transfer
libra2 account transfer --profile local --to "$ACCOUNT_ADDRESS" --amount 1
```
