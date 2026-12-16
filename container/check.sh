#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo '{"document":"Box 1 82123.00\nBox 2 9100.00"}' | bash container/run.sh | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["wages"]=="82123.00" and d["held"]=="9100.00";print("Mapping passed")'
echo '{"year":"2026","status":"Single","wages":"82000","held":"9000","rounded":true}' | bash container/run.sh | python3 -c 'import json,sys; d=json.load(sys.stdin);assert "82,000" in d["public"];print("Preview passed")'
docker --context desktop-linux run --rm --network=none --pull=never --entrypoint python3 private-refund:offline -c 'import runpy,socket,pathlib;pathlib.Path.read_text=lambda self:"1";socket.if_nameindex=lambda:[(1,"lo"),(2,"eth0")]
try: runpy.run_path("worker.py")
except SystemExit as e: assert "network none" in str(e); print("Extra interface rejected")
else: raise AssertionError()'
