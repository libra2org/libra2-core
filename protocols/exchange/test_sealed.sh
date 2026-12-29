#!/usr/bin/env bash
# Run from Core with R pointing at a completed, sealed XIII deployment.
set -euo pipefail
: "${R:?Select the sealed run}"
test -s "$R/checksums.sha256"
./genesis v130-checksums >/dev/null
for view in capabilities discovery negotiation agreement delivery verification wallet org alink \
  interoperability portable-recovery unscripted earned-intelligence abft fairness operators benchmark
do
  text=$(./genesis "v130-$view")
  [[ "$text" == "REPLAY $view $R/$(cat "$R/exchange")"$'\n'* ]]
  echo "$view OK"
done
for writer in exchange baseline audit observatory ai economics; do
  status=0
  text=$(./genesis "v130-$writer") || status=$?
  [[ $status == 2 && "$text" == 'Use a new R to change a sealed study' ]]
done
./genesis v130-checksums >/dev/null
