#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .build
stage=$(mktemp -d "$PWD/.build/image.XXXXXXXX")
mkdir "$stage/python_app" "$stage/container"
cp container/{Dockerfile,worker.py} "$stage/container/"
cp python_app/{app,jurisdictions,documents,privacy,refund,local_model}.py "$stage/python_app/"
docker --context desktop-linux build --network=none -f "$stage/container/Dockerfile" -t private-refund:offline "$stage"
