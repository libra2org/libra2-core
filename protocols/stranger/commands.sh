# shellcheck shell=bash
workshop="$core/protocols/stranger"
export LIBRA2_SIGNER_PY="$ROOT/libra2-python-sdk/.venv/bin/python"
run19() {
  local f=$1
  shift
  "$ALINK_PY" -B "$workshop/$f.py" "$@"
}
case "$cmd" in
  v190-help) cat "$workshop/README.md" ;;
  v190-doctor)
    command -v sandbox-exec clang rustc node >/dev/null
    test -x "$LIBRA2_SIGNER_PY"
    "$ALINK_PY" -B -c 'import cryptography,nacl'
    test -f "$ROOT/libra2-ts-sdk/examples/stranger.mts"
    test -f "$ROOT/libra2-python-sdk/examples/stranger.py" ;;
  v190-build)
    ./genesis v180-build
    CARGO_TARGET_DIR="$V/fed" cargo build --offline --locked --manifest-path protocols/independent/rust/Cargo.toml --bin stranger
    "$BIN/libra2" move test --package-dir "$workshop/workshop" --named-addresses institution=0x1234 --skip-fetch-latest-git-deps
    rustc --edition 2021 -O "$workshop/model.rs" -o "$V/sim19"
    lib=$(find "$BIN/build" -name libblst.a -print -quit)
    hdr=$(find "${CARGO_HOME:-$HOME/.cargo}/registry/src" -path '*/blst-*/blst/bindings/blst.h' -print -quit)
    test -s "$lib" && test -s "$hdr" || exit 2
    clang -dynamiclib -I"$(dirname "$hdr")" "$workshop/check_bls.c" "$lib" -o "$V/blst.dylib" ;;
  v190-baseline)
    test ! -e "$R/regression"
    R="$R/regression" ./genesis v180-tomorrow ;;
  v190-preregister|v190-packet|v190-operators|v190-status|v190-seal|v190-checksums|v190-observatory|v190-receipt|v190-performance|v190-admission|v190-recovery|v190-exit)
    run19 inspect19 "${cmd#v190-}" "$@" ;;
  v190-audit) run19 reconcile ;;
  v190-conformance) run19 test_profile; run19 interop ;;
  v190-pairings)
    require_lab
    (set -C; printf '%s\n' 'technical coverage only' >"$R/pairings.attempt")
    run19 campaign pairings 0 ;;
  v190-first-contact|v190-stranger|v190-reproduce)
    require_lab
    case "$cmd" in
      v190-first-contact) variant=technical ;;
      v190-stranger) variant=commercial ;;
      *) variant=reproduce ;;
    esac
    idx=${1:-0}
    [[ $idx =~ ^[012]$ ]] || exit 2
    if [[ ! -x "${STRANGER_CLIENT:-}" || -z "${STRANGER_SHA256:-}" ]]; then
      run19 inspect19 missing "$variant" "$idx"
      exit 3
    fi
    test -f "$R/prereg.json"
    cmp "$R/prereg.json" "$workshop/prereg.json"
    (set -C; printf '%s\n' "$STRANGER_SHA256" >"$R/$variant-$idx.attempt")
    run19 campaign "$variant" "$idx" ;;
  v190-pooling) test ! -e "$R/pooling.json"; run19 pooling ;;
  v190-enforcement) test ! -e "$R/replication.json"; "$ALINK_PY" -B protocols/market/replica.py ;;
  v190-intelligence) test ! -e "$R/frozen.ndjson"; "$ALINK_PY" -B protocols/market/intelligence.py ;;
  v190-economics)
    test ! -e "$R/histories.txt"
    "$V/sim19" > "$R/histories.txt"
    run19 economics ;;
  v190-all)
    for step in doctor build preregister packet conformance baseline pooling enforcement economics intelligence operators; do
      ./genesis "v190-$step"
    done
    if [[ ! -x "${STRANGER_CLIENT:-}" || -z "${STRANGER_SHA256:-}" ]]; then
      run19 inspect19 missing all 0
      run19 inspect19 observatory
      exit 3
    fi
    for step in first-contact stranger; do
      for i in 0 1 2; do ./genesis "v190-$step" "$i"; done
    done
    ./genesis v190-audit
    ./genesis v190-observatory ;;
  *) exit 2 ;;
esac
