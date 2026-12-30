# shellcheck shell=bash
market="$core/protocols/market"
export LIBRA2_SIGNER_PY="$ROOT/libra2-python-sdk/.venv/bin/python"
tool18(){ local file="$1";shift; "$ALINK_PY" -B "$market/$file.py" "$@"; }
case "$cmd" in
 v180-help) cat "$market/README.md" ;;
 v180-doctor)
    ./genesis v170-doctor
    for file in operator wallet choice link;do "$NODE" --check "$market/$file.mjs";done
    test -f "$ROOT/libra2-python-sdk/examples/agent_market.py"
    test -f "$ROOT/libra2-ts-sdk/examples/agent-market.mts"
    tool18 treasury ;;
 v180-build)
    ./genesis v170-build
    "$BIN/libra2" move test --package-dir "$market/market" --named-addresses institution=0x1234 --skip-fetch-latest-git-deps
    rustc --edition 2021 -O "$market/model.rs" -o "$V/sim18"
    rustc --edition 2021 -O "$market/participant.rs" -o "$V/participant18"
    tool18 tests
    tool18 treasury ;;
 v180-baseline)
    test ! -e "$R/regression"
    R="$R/regression" ./genesis v170-division ;;
 v180-tomorrow)
    require_lab
    unset MKT_PILOT
    n=0
    if [[ -s "$R/campaigns" ]];then n=$(wc -l < "$R/campaigns");fi
    (( n<3 )) || exit 2
    tool18 campaign "$n"
    tool18 audit18 ;;
 v180-audit) tool18 audit18 ;;
 v180-intelligence) test ! -e "$R/intelligence.json"; tool18 intelligence ;;
 v180-replication) test ! -e "$R/replication.json"; tool18 replica ;;
 v180-enforcement) require_lab; test ! -e "$R/trust.json"; mkdir "$R/trust"; R="$R/trust" tool18 trust ;;
 v180-economics) test ! -e "$R/economics.json";tool18 research ;;
 v180-market|v180-demand|v180-pricing|v180-reservations|v180-treasury|v180-concurrency|v180-admission|v180-renewal|v180-forecast|v180-consensus|v180-performance|v180-interoperability|v180-break-even) tool18 views "$cmd" ;;
 v180-observatory) tool18 observatory ;;
 v180-checksums)
    if [[ ! -e "$R/checksums.sha256" ]];then
      for f in observatory.html intelligence.json economics.json replication.json trust.json;do test -s "$R/$f";done
      test "$(wc -l <"$R/campaigns")" -eq 3
      tool18 audit18
      (cd "$R";find . -type f ! -path ./checksums.sha256 -print0|xargs -0 shasum -a 256 >checksums.sha256)
    fi
    (cd "$R";shasum -a 256 -c checksums.sha256) ;;
 v180-all)
    for step in doctor build baseline tomorrow tomorrow tomorrow intelligence replication enforcement economics audit market demand pricing reservations treasury concurrency admission renewal forecast consensus performance interoperability break-even observatory checksums;do ./genesis "v180-$step";done ;;
 *) exit 2 ;;
esac
