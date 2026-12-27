#!/usr/bin/env bash
# Inspect the locked runtime graph once. A failed graph query must fail CI.
set -euo pipefail
cd "$(dirname "$0")/../../.."
graph=$(cargo tree --locked --target aarch64-apple-darwin -p libra2 \
    -e normal --prefix none --format "{p}")
[[ "$graph" == "libra2 v"* ]] || { echo "Missing CLI dependency tree" >&2; exit 1; }
while read -r package rest; do
    case "$package" in
        pq-sys|openssl-sys)
            echo "Banned dependency $package $rest" >&2
            exit 1 ;;
    esac
done <<< "$graph"
echo "No banned runtime dependencies found"
