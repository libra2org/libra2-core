# Source after the common Genesis path, sealed study and chain restrictions.
xvdir="$core/protocols/unwritten"
export LIBRA2_SIGNER_PY="${LIBRA2_SIGNER_PY:-$ALINK_PY}"
xv(){ local script="$1";shift; "$ALINK_PY" -B "$xvdir/$script.py" "$@"; }
case "$cmd" in
 v150-help) cat "$xvdir/README.md" ;;
 v150-doctor)
   ./genesis v140-doctor
   "$LIBRA2_SIGNER_PY" -B -c 'import nacl,ecdsa'
   test -f "$ROOT/libra2-python-sdk/examples/institution.py"
   test -f "$ROOT/libra2-ts-sdk/examples/institution.mts" ;;
 v150-build)
   ./genesis v140-build
   "$BIN/libra2" move compile --package-dir "$xvdir/market" --named-addresses institution=0x1234 --skip-fetch-latest-git-deps
   rustc --edition 2021 -O "$xvdir/histories.rs" -o "$V/sim"
   xv tests ;;
 v150-baseline)
   if [[ -n "${GENESIS_XIV:-}" ]];then
     R="$GENESIS_XIV" ./genesis v140-checksums
     R="$GENESIS_XIV" ./genesis v140-audit
   else
     R="$V/runs/xiv" ./genesis v140-last-lot
   fi ;;
 v150-unwritten-order)
   require_lab
   n=0
   if [[ -s "$R/campaigns" ]];then n=$(wc -l < "$R/campaigns");fi
   (( n<3 )) || { echo 'Choose another study directory'; exit 2; }
   xv campaign "$((n))"
   xv audit15 ;;
 v150-audit) xv audit15 ;;
 v150-interoperability) xv tests; xv views interoperability ;;
 v150-institution|v150-treasury|v150-memory|v150-succession|v150-driver-loss|v150-new-business|v150-challenge|v150-consensus|v150-continuity|v150-break-even|v150-dissolution)
   xv views "${cmd#v150-}" ;;
 v150-intelligence) xv intelligence ;;
 v150-economics) xv research ;;
 v150-observatory) xv observatory ;;
 v150-checksums)
   cd "$R"
   if [[ ! -e checksums.sha256 ]];then
     test -s observatory.html && test -s economics.json && test -s intelligence.json && test "$(wc -l < campaigns)" -eq 3 || exit 2
     xv audit15
     find . -type f ! -name checksums.sha256 -print0 | xargs -0 shasum -a 256 > checksums.sha256
   fi
   shasum -a 256 -c checksums.sha256 ;;
 v150-all)
   for step in doctor build baseline unwritten-order unwritten-order unwritten-order audit intelligence economics institution treasury memory succession driver-loss new-business challenge interoperability consensus continuity break-even dissolution observatory checksums;do ./genesis "v150-$step";done ;;
 *) echo 'See ./genesis v150-help';exit 2 ;;
esac
