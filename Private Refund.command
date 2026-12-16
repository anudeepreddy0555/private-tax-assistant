#!/bin/bash
cd "$(dirname "$0")/python_app" || exit 1
exec python3 -B app.py
