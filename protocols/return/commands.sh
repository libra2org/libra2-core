# Loaded only by the core genesis router. Native subcommands keep the lab check.
rt="$core/protocols/return"
export LIBRA2_SIGNER_PY="$ROOT/libra2-python-sdk/.venv/bin/python"
offline25(){ sandbox-exec -f "$L/offline.sb" "$ALINK_PY" -B "$rt/$1.py" "${@:2}"; }
case "$cmd" in
 v250-doctor|v250-baseline|v250-build|v250-model|v250-conformance|v250-economy|v250-packet|v250-export|v250-crosswalk|v250-audit|v250-seal|v250-checksums) offline25 release25 "${cmd#v250-}" ;;
 v250-report) offline25 report25 "$R/observatory.html" ;;
 v250-return) require_lab; "$ALINK_PY" -B "$rt/trials25.py" returning "${1:-python}" ;;
 v250-trial) require_lab; "$ALINK_PY" -B "$rt/trials25.py" "${1:?trial name}" ;;
 v250-freeze) "$ALINK_PY" -B "$rt/market_run25.py" freeze "$V/private/plan" ;;
 v250-market) require_lab; "$ALINK_PY" -B "$rt/market_run25.py" run "$V/private/plan" "${1:?block}" ;;
 v250-independent) echo '{"status":"BLOCKED","requires":["unfamiliar consenting author","separate custody","separate site"]}'; exit 3 ;;
 *) echo "Unknown XXV command. Try v250-help." >&2; exit 2 ;;
esac
