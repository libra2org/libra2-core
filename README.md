<a href="https://libra2.org">
	<img width="100%" src="./.assets/libra2_banner.png" alt="Libra2 Banner" />
</a>

---

[![License](https://img.shields.io/badge/license-Apache-green.svg)](LICENSE)

Libra2 is an AI driven layer 1 blockchain built to support the future digital asset, crypto market, AI agent & virtual world.

Libra2 inherits Libra, Diem, and Libra2 technologies.

## Getting Started

* [Libra2 Foundation](https://libra2.org/)
* [Libra2 Developer Network](https://docs.libra2.org/)
* [Tutorials](https://https://libra2.org/tutorials)
* Join us on the [Libra2 Discord](https://discord.gg/XXUf99QJ)

## Contributing

You can learn more about contributing to the Libra2 project by reading our [Contribution Guide](https://github.com/libra2org/libra2-core/blob/main/CONTRIBUTING.md) and by viewing our [Code of Conduct](https://github.com/libra2org/libra2-core/blob/main/CODE_OF_CONDUCT.md).

Libra2 Core is licensed under [Apache 2.0](https://github.com/libra2org/libra2-core/blob/main/LICENSE).

## Local Devnet (Single Validator)

Run a local validator node with a faucet for development:

```bash
./scripts/devnet-up.sh          # starts REST, faucet, txn-stream
./scripts/devnet-up.sh --no-txn-stream
# REST: 127.0.0.1:8080, Faucet: 127.0.0.1:8081
```

Verify the gRPC transaction stream:

```bash
grpcurl -plaintext 127.0.0.1:50051 list
grpcurl -plaintext -d '{}' 127.0.0.1:50051 grpc.health.v1.Health/Check
grpcurl -plaintext -d '{}' 127.0.0.1:50051 libra2.txnstream.v1.TxnStream/GetChainId
```

When done, stop the node and clean up data:

```bash
./scripts/devnet-down.sh
```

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
