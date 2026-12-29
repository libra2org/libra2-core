# Sourced from the common Genesis launcher after lab isolation checks.
xi="$core/protocols/independent"
independent(){ "$ALINK_PY" -B "$xi/$1.py" "${@:2}"; }
export ALINK_RUST="${ALINK_RUST:-$V/fed-target/debug/alink-federation}"
case "$cmd" in
  v110-help) cat "$xi/README.md" ;;
  v110-doctor) ./genesis v100-doctor; test -x "$ALINK_RUST" || echo "Run v110-build" ;;
  v110-build) ./genesis v100-build
    CARGO_TARGET_DIR="$V/fed-target" cargo build --locked --manifest-path "$xi/rust/Cargo.toml" ;;
  v110-baseline) ./genesis v100-regression; ./genesis v100-alink ;;
  v110-operators|v110-identity) independent operators "$@" ;;
  v110-attestation) independent operators; swift "$xi/hardware.swift" ;;
  v110-abft|v110-election|v110-composition) require_lab; run chain "${1:-e2p1c1}" ;;
  v110-wallet) require_lab; run wallet_drill ;;
  v110-delegation) independent custody ;;
  v110-alink|v110-federation) independent conformance; independent directory ;;
  v110-market|v110-fairness) independent economy "${cmd#v110-}" ;;
  v110-founder-loss|v110-partition|v110-recovery)
    require_lab; independent founder ;;
  v110-benchmark) require_lab; independent study "$@" ;;
  v110-economics) independent economy economics "$(cat "$R/flagship")" ;;
  v110-audit) require_lab; independent inspect_run audit ;;
  v110-observatory) independent inspect_run view ;;
  v110-seal) ./genesis v100-seal ;;
  v110-checksums) ./genesis v100-checksums ;;
  v110-cleanup) ./genesis v100-cleanup
    for path in "$R" "$V/runs/repeat";do
      if [[ -d "$path/factorial" && ! -e "$path/checksums.sha256" ]];then touch "$path/factorial/stop";fi
    done ;;
  *) echo "See ./genesis v110-help";exit 2 ;;
esac
