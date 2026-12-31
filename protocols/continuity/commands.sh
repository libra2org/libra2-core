# shellcheck shell=bash
desk="$core/protocols/continuity"
export LIBRA2_SIGNER_PY="$ROOT/libra2-python-sdk/.venv/bin/python"
desk22() {
  local entry=$1
  shift
  sandbox-exec -f "$L/offline.sb" "$ALINK_PY" -B "$desk/$entry.py" "$@"
}
case "$cmd" in
  v220-help) cat "$desk/README.md" ;;
  v220-doctor) desk22 study22 doctor ;;
  v220-build)
    sandbox-exec -f "$L/offline.sb" cargo build --locked --offline -p libra2-genesis --bin agent-wallet
    ./genesis v220-conformance ;;
  v220-baseline)
    for suite in test_industry test_turnover; do
      sandbox-exec -f "$L/offline.sb" "$ALINK_PY" -B "$core/protocols/industry/$suite.py"
    done ;;
  v220-conformance)
    desk22 check22 conformance
    sandbox-exec -f "$L/offline.sb" "$BIN/libra2" move test --package-dir "$desk/workshop" --named-addresses institution=0x1234 --skip-fetch-latest-git-deps ;;
  v220-freeze) desk22 study22 freeze ;;
  v220-last-invoice|v220-stranger|v220-faults|v220-market)
    require_lab
    if [[ $# == 0 ]]; then
      case "$cmd" in
        v220-last-invoice) set -- last healthy fallback unpaid gone silent fixed ;;
        v220-stranger) set -- stranger ;;
        v220-faults) set -- split failed nosteward noheir ;;
        v220-market) set -- market0 market1 market2 ;;
      esac
    fi
    "$ALINK_PY" -B "$desk/study22.py" run "$@" ;;
  v220-interruptions|v220-quorum)
    require_lab
    script=drill
    [[ "$cmd" != v220-quorum ]] || script=partition
    export R="$R/$(printf '%s' "$cmd" | cut -c6-)"
    mkdir "$R"
    "$ALINK_PY" -B "$desk/$script.py" ;;
  v220-model) desk22 model22 ;;
  v220-soak) desk22 service ;;
  v220-choice) desk22 choice ;;
  v220-packet|v220-operators|v220-export|v220-transfer)
    desk22 check22 "$(printf '%s' "$cmd" | cut -c6-)" "$@" ;;
  v220-rebuild|v220-audit|v220-compare|v220-economics|v220-observatory|v220-seal|v220-checksums)
    desk22 assess "$(printf '%s' "$cmd" | cut -c6-)" ;;
  v220-all)
    test -z "$(ls -A "$R")" || exit 2
    for step in build doctor baseline packet operators freeze last-invoice stranger market faults interruptions quorum choice soak export rebuild audit observatory seal checksums; do
      test ! -e "$R/STOP" || exit 3
      ./genesis "v220-$step"
    done ;;
  *) exit 2 ;;
esac
