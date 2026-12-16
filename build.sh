#!/bin/bash
set -eu
cd "$(dirname "$0")"
export TMPDIR="$PWD/.build"
mkdir -p .build PrivateDraft.app/Contents/MacOS
swiftc -module-cache-path "$PWD/.build/modules" -parse-as-library Draft.swift -o .build/PrivateDraft
cp Info.plist PrivateDraft.app/Contents/
cp .build/PrivateDraft PrivateDraft.app/Contents/MacOS/
codesign --force --sign - --entitlements permissions.plist PrivateDraft.app
codesign --verify --strict PrivateDraft.app
.build/PrivateDraft --test
