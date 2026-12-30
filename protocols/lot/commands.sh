# Invoked by genesis under the same private study and chain-4 guards as XIII.
lot="$core/protocols/lot"
export LIBRA2_SIGNER_PY="${LIBRA2_SIGNER_PY:-$ALINK_PY}" EXCHANGE_LINK="$V/fed/debug/exchange-link"
xiv(){ local script="$1"; shift; "$ALINK_PY" -B "$lot/$script.py" "$@"; }
case "$cmd" in
  v140-help) cat "$lot/README.md" ;;
  v140-doctor) ./genesis v130-doctor
    xiv test_lot ;;
  v140-build) ./genesis v130-build
    "$BIN/libra2" move compile --package-dir "$lot/market" --named-addresses institution=0x1234 --skip-fetch-latest-git-deps ;;
  v140-baseline)
    for step in exchange audit ai economics observatory checksums;do R="$V/runs/xiii" ./genesis "v130-$step";done ;;
  v140-last-lot)
    require_lab
    n=0
    if [[ -f "$R/campaigns" ]]; then n=$(wc -l < "$R/campaigns");fi
    [[ "${1:-$((n))}" = "$((n))" ]] || { echo 'Use the next unused deployment index';exit 2; }
    xiv campaign "$((n))"
    xiv audit14 ;;
  v140-audit) xiv audit14 ;;
  v140-intelligence) xiv intelligence ;;
  v140-economics) xiv research ;;
  v140-observatory) xiv observatory ;;
  v140-inventory|v140-commitments|v140-verification|v140-disappearance|v140-disputes|v140-wallet|v140-interoperability|v140-consensus|v140-break-even)
    xiv views "${cmd#v140-}" ;;
  v140-checksums)
    cd "$R"
    if [[ ! -e checksums.sha256 ]];then
      test -s observatory.html && test -s economics.json && test -s intelligence.json || exit 2
      test "$(wc -l < campaigns)" -ge 3 || exit 2
      xiv audit14
      find . -type f ! -name checksums.sha256 -print0 | xargs -0 shasum -a 256 > checksums.sha256
    fi
    shasum -a 256 -c checksums.sha256 ;;
  v140-all)
    for step in doctor build baseline last-lot last-lot last-lot audit intelligence economics inventory commitments verification disappearance disputes wallet interoperability consensus break-even observatory checksums; do
      ./genesis "v140-$step"
    done ;;
  *) echo 'See ./genesis v140-help';exit 2 ;;
esac
