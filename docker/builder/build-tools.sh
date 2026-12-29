#!/bin/bash
# Copyright (c) Libra2
# SPDX-License-Identifier: Apache-2.0
set -e

PROFILE=cli
# The framework command changes to dist/. Reuse the same Cargo target there.
if [[ "$CARGO_TARGET_DIR" != /* ]]; then
    export CARGO_TARGET_DIR="$PWD/$CARGO_TARGET_DIR"
fi

echo "Building tools and services docker images"
echo "PROFILE: $PROFILE"
echo "CARGO_TARGET_DIR: $CARGO_TARGET_DIR"

# Build all the rust binaries
cargo build --locked --profile=$PROFILE \
    -p libra2 \
    -p libra2-backup-cli \
    -p libra2-faucet-service \
    -p libra2-fn-check-client \
    -p libra2-node-checker \
    -p libra2-openapi-spec-generator \
    -p libra2-telemetry-service \
    -p libra2-keyless-pepper-service \
    -p libra2-debugger \
    -p libra2-transaction-emitter \
    -p libra2-api-tester \
    "$@"

# After building, copy the binaries we need to `dist` since the `target` directory is used as docker cache mount and only available during the RUN step
BINS=(
    libra2
    libra2-faucet-service
    libra2-node-checker
    libra2-openapi-spec-generator
    libra2-telemetry-service
    libra2-keyless-pepper-service
    libra2-fn-check-client
    libra2-debugger
    libra2-transaction-emitter
    libra2-api-tester
)

mkdir dist

for BIN in "${BINS[@]}"; do
    cp $CARGO_TARGET_DIR/$PROFILE/$BIN dist/$BIN
done

# Build the Libra2 Move framework and place it in dist. It can be found afterwards in the current directory.
echo "Building the Libra2 Move framework..."
(cd dist && cargo run --locked --profile=$PROFILE --package libra2-framework -- release)
