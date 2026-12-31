# shellcheck shell=bash
constitution="$core/protocols/constitution"
case "$cmd" in
  v200-help) cat "$constitution/README.md" ;;
  v200-test) "$ALINK_PY" -B "$constitution/test_constitution.py" ;;
  v200-move) "$BIN/libra2" move test --package-dir "$constitution/workshop" --named-addresses institution=0x1234 --skip-fetch-latest-git-deps ;;
  v200-trial)
    require_lab
    export LIBRA2_SIGNER_PY="$ROOT/libra2-python-sdk/.venv/bin/python"
    test -x "$LIBRA2_SIGNER_PY" && test -s "$V/blst.dylib" || exit 2
    (set -C; printf '%s\n' 'technical trial only' >"$R/constitution.attempt")
    "$ALINK_PY" -B "$constitution/trial.py"
    "$ALINK_PY" -B "$constitution/audit20.py" ;;
  v200-compare) "$ALINK_PY" -B "$constitution/crosscheck.py" "$@" ;;
  v200-rebuild) sandbox-exec -f "$L/offline.sb" "$ALINK_PY" -B "$constitution/rebuild.py" ;;
  v200-audit) "$ALINK_PY" -B "$constitution/audit20.py" ;;
  v200-economics) "$ALINK_PY" -B "$constitution/costs20.py" "$@" ;;
  *) exit 2 ;;
esac
