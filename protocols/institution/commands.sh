# Sourced by genesis with private study paths and restrictive permissions.
institution="$core/protocols/institution"
export LIBRA2_SIGNER_PY="${LIBRA2_SIGNER_PY:-$ALINK_PY}"
xii(){ "$ALINK_PY" -B "$institution/$1.py" "${@:2}"; }
need_run(){ require_lab; if [[ ! -s "$R/cooperative" ]]; then xii cooperative; fi; }
case "$cmd" in
  v120-help) cat "$institution/README.md" ;;
  v120-doctor) ./genesis v100-doctor
    "$LIBRA2_SIGNER_PY" -c 'import nacl,ecdsa'
    test -f "$ROOT/libra2-python-sdk/libra2_sdk/agent_org.py"
    test -f "$ROOT/libra2-ts-sdk/examples/agent-org-link.mts"
    echo "Study $R" ;;
  v120-build)
    cargo build --locked -p libra2-node -p libra2-genesis --features libra2-node/agent-bft-lab --bin libra2-node --bin evolution --bin agent-wallet
    cargo build --locked -p libra2 --bin libra2
    CARGO_TARGET_DIR="$V/fed" cargo build --locked --manifest-path protocols/independent/rust/Cargo.toml --bins ;;
  v120-baseline)
    export ALINK_RUST="$V/fed/debug/alink-federation"
    R="$V/runs/baseline" ./genesis v110-alink
    R="$V/runs/baseline" ./genesis v110-delegation
    R="$V/runs/baseline" ./genesis v110-founder-loss ;;
  v120-benchmark)
    require_lab
    export R="$V/runs/replication"
    mkdir -p "$R"
    xii replicate "$@"
    ;;
  v120-org|v120-charter|v120-membership|v120-treasury|v120-delegation|v120-concurrency|v120-wallet|v120-alink|v120-interoperability|v120-market|v120-earned-capital|v120-abft|v120-fairness|v120-operators|v120-succession|v120-founder-loss|v120-new-customer|v120-recovery|v120-dissolution)
    need_run; xii report; echo "$R/$(cat "$R/cooperative")" ;;
  v120-ai) xii planner ;;
  v120-economics) xii research ;;
  v120-audit) require_lab; xii replay cooperative; xii report; xii test_rules ;;
  v120-observatory) need_run; xii observatory ;;
  v120-docs) (cd "$ROOT/libra2-docs"; LIBRA2_CORE="$core" pnpm docs:verify) ;;
  v120-checksums)
    cd "$R"
    if [[ ! -f checksums.sha256 ]]; then
      test -f cooperative
      test -s "$(cat cooperative)/reconciliation.json"
      find . -type f ! -name checksums.sha256 -print0 | xargs -0 shasum -a 256 > checksums.sha256
    fi
    shasum -a 256 -c checksums.sha256 ;;
  v120-cleanup)
    for entry in "$V"/active/z-x-*-*; do
      [[ -f "$entry" && "$entry" != *.stop ]] && touch "$entry.stop"
    done
    if [[ -d "$V/runs/replication/factorial" ]];then touch "$V/runs/replication/factorial/stop";fi ;;
  *) echo 'See ./genesis v120-help';exit 2 ;;
esac
