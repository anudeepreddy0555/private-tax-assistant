#!/bin/bash
set -eu
cd "$(dirname "$0")"
mkdir -p ../.build/modules
swiftc -module-cache-path "$PWD/../.build/modules" FileReader.swift Window.swift -o RefundWindow
