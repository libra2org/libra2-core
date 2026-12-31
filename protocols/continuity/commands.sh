# shellcheck shell=bash
desk="$core/protocols/continuity"
export LIBRA2_SIGNER_PY="$ROOT/libra2-python-sdk/.venv/bin/python"
desk22(){ local entry=$1; shift; sandbox-exec -f "$L/offline.sb" "$ALINK_PY" -B "$desk/$entry.py" "$@"; }
case "$cmd" in
  v220-doctor) desk22 study22 doctor ;;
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
  v220-model) desk22 model22 ;;
  v220-soak) desk22 service ;;
  *) exit 2 ;;
esac
