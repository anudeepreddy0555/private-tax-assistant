#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
opts=(--init)
if [[ ${1:-} == review ]]; then
    opts+=(--mount "type=bind,src=$PWD/.local-ollama/models,dst=/models,readonly")
fi
exec docker --context desktop-linux run --rm --pull=never -i --network=none \
    --read-only --log-driver=none --cap-drop=ALL --security-opt=no-new-privileges \
    --user "$(id -u):$(id -g)" --tmpfs /tmp:rw,nosuid,nodev,size=256m \
    "${opts[@]}" private-refund:offline
