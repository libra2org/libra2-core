# Source from the Genesis launcher. Preserve every prior profile and test policy.
exchange="$core/protocols/exchange"
export LIBRA2_SIGNER_PY="${LIBRA2_SIGNER_PY:-$ALINK_PY}"
export EXCHANGE_LINK="$V/fed/debug/exchange-link"
xiii(){ local script="$1"; shift; "$ALINK_PY" -B "$exchange/$script.py" "$@"; }
case "$cmd" in
  v130-help) cat "$exchange/README.md" ;;
  v130-doctor)
    ./genesis v120-doctor
    "$ALINK_PY" -c 'import cryptography,nacl'
    "$NODE" --experimental-strip-types -e 'process.stdout.write(process.version+"\n")'
    test -s "$ROOT/libra2-ts-sdk/examples/agent-exchange.mts"
    test -s "$ROOT/libra2-python-sdk/examples/agent_exchange.py" ;;
  v130-build) ./genesis v120-build
    "$BIN/libra2" move compile --package-dir "$exchange/market" --named-addresses institution=0x1234 --skip-fetch-latest-git-deps ;;
  v130-baseline)
    R="$V/runs/xii" ./genesis v120-founder-loss
    R="$V/runs/xii" ./genesis v120-audit
    xiii baseline ;;
  v130-exchange)
    require_lab
    test ! -e "$R/exchange" || { echo "Choose a new R for a fresh deployment"; exit 2; }
    xiii campaign
    xiii accounting ;;
  v130-ai) xiii intelligence ;;
  v130-economics) xiii research13 ;;
  v130-audit)
    require_lab
    "$ALINK_PY" -B "$core/protocols/institution/replay.py" exchange
    xiii accounting
    xiii controls ;;
  v130-observatory) xiii observatory ;;
  v130-docs) (cd "$ROOT/libra2-docs"; LIBRA2_CORE="$core" pnpm docs:verify) ;;
  v130-checksums)
    cd "$R"
    if [[ ! -e checksums.sha256 ]];then
      test -s "$(cat exchange)/accounting.json"
      test -s "$(cat exchange)/controls.json"
      find . -type f ! -name checksums.sha256 -print0 | xargs -0 shasum -a 256 > checksums.sha256
    fi
    shasum -a 256 -c checksums.sha256 ;;
  v130-cleanup)
    if [[ -s "$R/active-exchange" ]];then
      read -r run < "$R/active-exchange"
      [[ "$run" =~ ^z-x-e2p1c1-[0-9]+$ && -f "$V/active/$run" ]] && touch "$V/active/$run.stop"
    fi
    echo "No persistent server. Deployment workers terminate on exit." ;;
  v130-capabilities|v130-discovery|v130-negotiation|v130-agreement|v130-delivery|v130-verification|v130-wallet|v130-org|v130-alink|v130-interoperability|v130-portable-recovery|v130-unscripted|v130-earned-intelligence|v130-abft|v130-fairness|v130-operators|v130-benchmark)
    xiii view "$cmd" ;;
  *) echo "See ./genesis v130-help";exit 2 ;;
esac
