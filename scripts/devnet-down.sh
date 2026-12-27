#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
state=${LIBRA2_DEVNET_STATE:-"$PWD/target/local-devnet"}
[[ -d "$state" ]] || exit 0
state=$(cd "$state" && pwd -P)
[[ -f "$state/pid" ]] || exit 1
read -r pid <"$state/pid"
[[ "$pid" =~ ^[1-9][0-9]+$ ]] || exit 1
if kill -0 "$pid" 2>/dev/null; then
    cmd=$(ps -ww -p "$pid" -o command=)
    [[ "$cmd" == *"libra2 node run-localnet "*"--test-dir $state/data "* ]] || exit 1
    kill -TERM "$pid"
    for ((i=0;i<50;i++)); do
        kill -0 "$pid" 2>/dev/null || break
        sleep .2
    done
    if kill -0 "$pid" 2>/dev/null; then exit 1; fi
fi
dest="$state.stopped.$pid.$(date +%s)"
[[ ! -e "$dest" ]]
mv "$state" "$dest"
echo "Stopped local devnet. Preserved $dest"
