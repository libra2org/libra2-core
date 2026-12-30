# shellcheck shell=bash
mesh="$core/protocols/mesh"
export LIBRA2_SIGNER_PY="$ROOT/libra2-python-sdk/.venv/bin/python"
mesh_tool(){ "$ALINK_PY" -B "$mesh/$1.py" "${@:2}"; }
case "$cmd" in
 v170-help) cat "$mesh/README.md" ;;
 v170-doctor)
    ./genesis v160-doctor
    "$NODE" --check "$mesh/operator.mjs"
    test -x "$LIBRA2_SIGNER_PY"
    test -f "$ROOT/libra2-ts-sdk/examples/mesh-specialist.mts"
    "$ALINK_PY" -B -c 'import nacl,cryptography,sqlite3' ;;
 v170-build)
    ./genesis v160-build
    "$BIN/libra2" move compile --package-dir "$mesh/market" --named-addresses institution=0x1234 --skip-fetch-latest-git-deps
    rustc --edition 2021 -O "$mesh/model.rs" -o "$V/sim17"
    rustc --edition 2021 -O "$mesh/specialist.rs" -o "$V/specialist"
    mesh_tool tests
    "$NODE" "$mesh/test.mjs" ;;
 v170-baseline)
    test ! -e "$R/regression"
    R="$R/regression" ./genesis v160-last-sponsor ;;
 v170-division)
    require_lab
    unset MESH_PILOT
    n=0
    if [[ -s "$R/campaigns" ]];then n=$(wc -l <"$R/campaigns");fi
    (( n<3 )) || exit 2
    mesh_tool campaign "$n"
    mesh_tool audit17 ;;
 v170-mesh|v170-capabilities|v170-production|v170-negotiation|v170-treasury|v170-compensation|v170-challenge|v170-batch|v170-recovery|v170-interoperability|v170-consensus|v170-performance|v170-break-even) mesh_tool views "${cmd#v170-}" ;;
 v170-audit) mesh_tool audit17 ;;
 v170-intelligence) test ! -e "$R/intelligence.json"; mesh_tool intelligence ;;
 v170-economics) test ! -e "$R/economics.json"; mesh_tool research ;;
 v170-observatory) mesh_tool observatory ;;
 v170-checksums)
    if [[ ! -e "$R/checksums.sha256" ]];then
      test -s "$R/observatory.html" && test -s "$R/economics.json" && test -s "$R/intelligence.json" && test "$(wc -l < "$R/campaigns")" -eq 3 || exit 2
      mesh_tool audit17
      (cd "$R"; find . -type f ! -path ./checksums.sha256 -print0 | xargs -0 shasum -a 256 >checksums.sha256)
    fi
    (cd "$R";shasum -a 256 -c checksums.sha256) ;;
 v170-all)
    for s in doctor build baseline division division division audit mesh capabilities production negotiation treasury compensation challenge batch recovery interoperability consensus performance intelligence economics break-even observatory checksums; do
       ./genesis "v170-$s"
    done ;;
 *) exit 2 ;;
esac
