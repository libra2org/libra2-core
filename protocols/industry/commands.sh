# shellcheck shell=bash
industry="$core/protocols/industry"
export LIBRA2_SIGNER_PY="$ROOT/libra2-python-sdk/.venv/bin/python"
stage21() { local entry=$1; shift; "$ALINK_PY" -B "$industry/$entry.py" "$@"; }
case "$cmd" in
  v210-freeze) stage21 continuity register "$@" ;;
  v210-continuity) require_lab; stage21 continuity execute "$@" ;;
  v210-history) sandbox-exec -f "$L/offline.sb" "$ALINK_PY" -B "$industry/history21.py" "$@" ;;
  v210-help) cat "$industry/README.md" ;;
  v210-doctor)
    command -v sandbox-exec node go rustc >/dev/null
    test -x "$LIBRA2_SIGNER_PY" && test -f "$ROOT/libra2-ts-sdk/examples/agent-ops.mts" || exit 2
    "$ALINK_PY" -B -c 'import nacl,cryptography' ;;
  v210-build)
    ./genesis v190-build
    "$BIN/libra2" move test --package-dir "$industry/workshop" --named-addresses institution=0x1234 --skip-fetch-latest-git-deps ;;
  v210-baseline) ./genesis v200-test ;;
  v210-model) stage21 model ;;
  v210-conformance)
    ./genesis v210-model
    stage21 test_industry
    stage21 test_turnover
    "$BIN/libra2" move test --package-dir "$industry/workshop" --named-addresses institution=0x1234 --skip-fetch-latest-git-deps ;;
  v210-industry|v210-recovery|v210-soak)
    require_lab
    test -s "$V/blst.dylib" && test -x "$V/fed/debug/agent-ops" || exit 2
    stage21 study execute "${cmd#v210-}" "$@" ;;
  v210-rebuild) sandbox-exec -f "$L/offline.sb" "$ALINK_PY" -B "$industry/study.py" rebuild "$@" ;;
  v210-compare|v210-audit|v210-preregister|v210-checksums|v210-seal|v210-packet|v210-operators|v210-economics|v210-observatory)
    stage21 study "${cmd#v210-}" "$@" ;;
  v210-all)
    test -z "$(ls -A "$R")" || exit 2
    for step in doctor build baseline conformance packet preregister industry recovery soak audit compare rebuild economics observatory operators seal checksums; do
      ./genesis "v210-$step"
    done ;;
  *) exit 2 ;;
esac
