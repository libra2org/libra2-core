# shellcheck shell=bash
ops="$core/protocols/agentops"
export LIBRA2_SIGNER_PY="$ROOT/libra2-python-sdk/.venv/bin/python"
xvi(){ local script="$1";shift; "$ALINK_PY" -B "$ops/$script.py" "$@"; }
case "$cmd" in
 v160-help) cat "$ops/README.md" ;;
 v160-doctor)
   ./genesis v150-doctor
   "$NODE" --experimental-strip-types --check "$ROOT/libra2-ts-sdk/examples/agent-ops.mts"
   "$ALINK_PY" -c 'import cryptography,nacl,sqlite3'
   test -f "$ROOT/libra2-python-sdk/examples/agent_ops.py"
   test -x /usr/bin/curl ;;
 v160-build)
   ./genesis v150-build
   CARGO_TARGET_DIR="$V/fed" cargo build --offline --locked --manifest-path protocols/independent/rust/Cargo.toml --bin agent-ops
   "$BIN/libra2" move compile --package-dir "$ops/market" --named-addresses institution=0x1234 --skip-fetch-latest-git-deps
   rustc --edition 2021 -O "$ops/model.rs" -o "$V/sim16"
   xvi tests ;;
 v160-baseline)
   if [[ -n "${GENESIS_XV_PATH:-}" ]];then
     R="$GENESIS_XV_PATH" ./genesis v150-checksums
     R="$GENESIS_XV_PATH" ./genesis v150-audit
   else
     R="$R/xv" ./genesis v150-unwritten-order
   fi ;;
 v160-last-sponsor)
   require_lab
   n=0
   if [[ -s "$R/campaigns" ]];then n=$(wc -l < "$R/campaigns");fi
   (( n<3 )) || { echo "Use a new R";exit 2; }
   xvi campaign "$((n))"
   xvi audit16 ;;
 v160-audit) xvi audit16 ;;
 v160-sdk-native) xvi tests ;;
 v160-information) xvi information ;;
 v160-replication) xvi replication ;;
 v160-economics) xvi economics ;;
 v160-observatory) xvi observatory ;;
 v160-operators|v160-remote|v160-wallet|v160-gas|v160-renewal|v160-verification|v160-operator-loss|v160-consensus|v160-performance|v160-break-even)
   xvi views "$(echo "$cmd"|cut -c6-)" ;;
 v160-checksums)
   if [[ ! -e "$R/checksums.sha256" ]];then
     test -s "$R/observatory.html" && test -s "$R/economics.json" && test -s "$R/information.json" && test -s "$R/replication.json" && test "$(wc -l < "$R/campaigns")" -eq 3 || exit 2
     xvi audit16
     (cd "$R";find . -type f ! -path ./checksums.sha256 -print0 | xargs -0 shasum -a 256 >checksums.sha256)
   fi
   (cd "$R";shasum -a 256 -c checksums.sha256) ;;
 v160-all)
   for s in doctor build baseline last-sponsor last-sponsor last-sponsor audit sdk-native replication information economics operators remote wallet gas renewal verification operator-loss consensus performance break-even observatory checksums;do
    ./genesis "v160-$s"
   done ;;
 *) echo 'See ./genesis v160-help';exit 2 ;;
esac
