# Loaded only by the core genesis router. Native subcommands retain the lab check.
std="$core/protocols/standard"
export LIBRA2_SIGNER_PY="$ROOT/libra2-python-sdk/.venv/bin/python"
offline23(){
  sandbox-exec -f "$L/offline.sb" "$ALINK_PY" -B "$std/$1.py" "${@:2}"
}
case "$cmd" in
 v230-doctor) offline23 release doctor ;;
 v230-baseline) offline23 release baseline ;;
 v230-build)
    offline23 release build
    offline23 conformance ;;
 v230-model) offline23 state23 ;;
 v230-vectors|v230-effects|v230-conformance) offline23 conformance ;;
 v230-discovery) sandbox-exec -f "$L/loopback.sb" "$ALINK_PY" -B "$std/discover.py" "$R/discovery" ;;
 v230-first-contact)
    sandbox-exec -f "$L/loopback.sb" "$ALINK_PY" -B "$std/interop.py" "$R/contact" ;;
 v230-replicas) offline23 replication "$R/replicas" "$R/contact/0" ;;
 v230-switch|v230-last-claim)
    require_lab
    "$ALINK_PY" -B "$std/switch.py" "${1:-last}" ;;
 v230-faults) require_lab; "$ALINK_PY" -B "$std/worlds.py" ;;
 v230-freeze) offline23 release freeze ;;
 v230-endurance) require_lab; "$ALINK_PY" -B "$std/endurance.py" ;;
 v230-rebuild) offline23 extract "$R" "$V/runs/${R##*/}-replay" ;;
 v230-comparison) require_lab; "$ALINK_PY" -B "$std/matched.py" ;;
 v230-market) sandbox-exec -f "$L/loopback.sb" "$ALINK_PY" -B "$std/market23.py" ;;
 v230-proof-grid)
    [[ $# == 2 ]] || exit 2
    offline23 proof_grid "$1" "$2" ;;
 v230-audit) offline23 release audit ;;
 v230-independent) offline23 release independent ;;
 v230-packet|v230-export|v230-seal|v230-report|v230-checksums)
    offline23 release "${cmd#v230-}" ;;
 *) echo "Unknown XXIII command" >&2; exit 2 ;;
esac
