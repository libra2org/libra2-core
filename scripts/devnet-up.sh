#!/usr/bin/env bash
# Disposable loopback devnet. No directory reuse or global process matching.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
state=${LIBRA2_DEVNET_STATE:-"$PWD/target/local-devnet"}
bin=${LIBRA2_BIN_DIR:-"${CARGO_TARGET_DIR:-target}/debug"}
# Keep the public local default. On hosted CI use a port below the
# ephemeral range for both the node and the committed-transaction probe.
default_port=50052
if [[ "${GITHUB_ACTIONS:-}" == true ]]; then default_port=15052; fi
stream_port=${LIBRA2_BCS_STREAM_PORT:-$default_port}
flags=(--bcs-stream-port "$stream_port")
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
trap 'LIBRA2_DEVNET_STATE="$state" scripts/devnet-down.sh' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
LIBRA2_DISABLE_TELEMETRY=1 APTOS_DISABLE_TELEMETRY=1 nohup "$bin/libra2" node run-localnet \
  --bind-to 127.0.0.1 --test-dir "$state/data" "${flags[@]}" </dev/null >"$state/node.log" 2>&1 &
pid=$!
echo "$pid" >"$state/pid"
# Never dump the node log into CI. It can contain private deployment data.
# Publish only the failing probe, the child status and fixed error labels.
startup_failed() {
  echo "Devnet startup failed after ${SECONDS}s: $1 (probe=$probe)" >&2
  for indicator in 'Address already in use' 'No space left on device' 'Too many open files' \
    'Resource temporarily unavailable' 'Permission denied' 'panicked at' \
    'Node stopped unexpectedly' 'txn-stream server task finished' 'timed out' \
    'txn-stream server failed' 'txn-stream task panicked' 'bind txnstream' 'serve txnstream'; do
    if grep -Fqi -- "$indicator" "$state/node.log"; then
      echo "Local diagnostic matched: $indicator" >&2
    fi
  done
  return 1
}
check_child() {
  if ! kill -0 "$pid" 2>/dev/null; then
    local rc=0
    wait "$pid" || rc=$?
    startup_failed "node exited with status $rc"
  fi
}
SECONDS=0
probe=node
for ((i=0;i<150;i++)); do
  check_child
  if ! curl -fsS --max-time 2 http://127.0.0.1:8080/v1 >/dev/null 2>&1; then
    probe=node
  elif ! curl -fsS --max-time 2 http://127.0.0.1:8081/ >/dev/null 2>&1; then
    probe=faucet
  elif [[ "${1:-}" != --no-txn-stream ]] && ! "$bin/txnstream-server" --probe --addr "127.0.0.1:$stream_port"; then
    probe=stream
  else
    check_child
    echo "Local devnet ready in $state"
    trap - EXIT INT TERM
    exit 0
  fi
  sleep 1
done
startup_failed "readiness timeout"
