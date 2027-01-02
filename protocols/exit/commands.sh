# Loaded only by the core genesis router. Native subcommands retain the lab check.
ex="$core/protocols/exit"
export LIBRA2_SIGNER_PY="$ROOT/libra2-python-sdk/.venv/bin/python"
offline24(){
  sandbox-exec -f "$L/offline.sb" "$ALINK_PY" -B "$ex/$1.py" "${@:2}"
}
case "$cmd" in
 v240-doctor|v240-baseline|v240-build|v240-model|v240-vectors|v240-conformance|v240-reserve|v240-packet|v240-export|v240-crosswalk|v240-faults|v240-independent|v240-audit|v240-seal|v240-checksums)
    offline24 release24 "${cmd#v240-}" "$@" ;;
 v240-forgotten-order|v240-replace)
    require_lab; "$ALINK_PY" -B "$ex/forgotten.py" "${1:-node}" "${2:-held}" "${3:-0}" ;;
 v240-discover|v240-safe-actions)
    [[ -f "$R/trust.json" ]] || { echo "R/trust.json required: pin, waypoint, minimum, introduced, principal, addresses.publisher, url" >&2; exit 2; }
    mkdir "$R/inspect" && cp "$R/trust.json" "$R/inspect/" && cd "$R/inspect" && sandbox-exec -f "$L/loopback.sb" "$ALINK_PY" -B "$ex/client.py" inspect ;;
 v240-exit) require_lab; "$ALINK_PY" -B "$ex/limits.py" ;;
 v240-succession) require_lab; "$ALINK_PY" -B "$ex/continuity24.py" "${1:-failed}" "${2:-0}" ;;
 v240-freeze) "$ALINK_PY" -B "$ex/window.py" freeze ;;
 v240-endurance) require_lab; "$ALINK_PY" -B "$ex/window.py" start ;;
 v240-drain) "$ALINK_PY" -B "$ex/economics.py" drain "$R" ;;
 v240-comparison|v240-market) offline24 economics "${cmd#v240-}" ;;
 v240-first-contact) sandbox-exec -f "$L/loopback.sb" "$ALINK_PY" -B "$core/protocols/standard/interop.py" "$R/contact" ;;
 v240-rebuild) sandbox-exec -f "$L/offline.sb" "$ALINK_PY" -B "$core/protocols/standard/extract.py" "$R" "$V/runs/${R##*/}-replay" ;;
 v240-report) offline24 report24 "$R/observatory.html" "$V/release/economics.json" "$V"/runs/forgotten-*/ ;;
 *) echo "Unknown XXIV command" >&2; exit 2 ;;
esac
