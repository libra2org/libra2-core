#!/usr/bin/env bash
# Disposable loopback devnet. No directory reuse or global process matching.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
state=${LIBRA2_DEVNET_STATE:-"$PWD/target/local-devnet"}
bin=${LIBRA2_BIN_DIR:-"${CARGO_TARGET_DIR:-target}/debug"}
flags=(--bcs-stream-port 50052)
case "${1:-}" in
 --no-txn-stream) flags=(--no-txn-stream);;
 "") ;;
 *) exit 2;;
esac
if [[ -z "${LIBRA2_BIN_DIR:-}" ]]; then
    cargo build --locked -p libra2 -p libra2-txnstream-server
fi
mkdir -p "$(dirname "$state")"
mkdir "$state"
state=$(cd "$state" && pwd -P)
trap 'LIBRA2_DEVNET_STATE="$state" scripts/devnet-down.sh' ERR INT TERM
LIBRA2_DISABLE_TELEMETRY=1 APTOS_DISABLE_TELEMETRY=1 nohup "$bin/libra2" node run-localnet \
  --bind-to 127.0.0.1 --test-dir "$state/data" "${flags[@]}" </dev/null >"$state/node.log" 2>&1 &
pid=$!
echo "$pid" >"$state/pid"
for ((i=0;i<150;i++)); do
  kill -0 "$pid"
  if curl -fsS --max-time 2 http://127.0.0.1:8080/v1 >/dev/null 2>&1 &&
     curl -fsS --max-time 2 http://127.0.0.1:8081/ >/dev/null 2>&1 &&
     { [[ "${1:-}" == --no-txn-stream ]] || "$bin/txnstream-server" --probe; }; then
    echo "Local devnet ready in $state"
    exit 0
  fi
  sleep 1
done
echo "Readiness timeout in $state/node.log" >&2
false
