#!/bin/bash
set -eu
cd "$(dirname "$0")"
umask 077
export HOME="$PWD/.local-ollama"
export OLLAMA_NO_CLOUD=1
export OLLAMA_MODELS="$HOME/models"
export OLLAMA_HOST=127.0.0.1:11439
export OLLAMA_CONTEXT_LENGTH=4096
export TMPDIR="$HOME/tmp"
export XDG_CACHE_HOME="$HOME/cache"
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy OLLAMA_DEBUG OLLAMA_ORIGINS
mkdir -p "$OLLAMA_MODELS" "$TMPDIR" "$XDG_CACHE_HOME"
case "${1:-serve}" in
  download)
    "$HOME/bin/ollama" serve > "$HOME/download.log" 2>&1 &
    server=$!
    trap 'kill "$server" 2>/dev/null || true' EXIT
    sleep 2
    kill -0 "$server" || { tail -5 "$HOME/download.log"; exit 1; }
    curl -qfsSN -H 'Content-Type: application/json' -d '{"model":"qwen3-vl:8b","stream":false}' http://127.0.0.1:11439/api/pull
    "$HOME/bin/ollama" list ;;
  serve) exec sandbox-exec -f "$PWD/offline.sb" "$HOME/bin/ollama" serve ;;
  *) exit 2 ;;
esac
