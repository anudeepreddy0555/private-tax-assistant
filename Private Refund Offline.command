#!/bin/bash
set -eu
cd "$(dirname "$0")/python_app"
export PATH="/usr/local/bin:$PATH"
export PRIVATE_REFUND_CONTAINER=1
exec python3 -B app.py
