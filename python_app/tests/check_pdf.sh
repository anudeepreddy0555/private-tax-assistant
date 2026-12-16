#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p ../.build/modules
swiftc -module-cache-path "$PWD/../.build/modules" FileReader.swift tests/main.swift -o ../.build/checkmapping
../.build/checkmapping | python3 -B app.py --worker | python3 -c '
import json,sys
data=json.load(sys.stdin)
assert data["wages"]=="82000.00" and data["held"]=="9000.00"
assert "Box 3" not in data["boxed"]
assert "Box 4 · Social Security tax withheld: $5,500.00" in data["boxed"]
print(data["boxed"])'
swiftc -module-cache-path "$PWD/../.build/modules" FileReader.swift tests/mortgage/main.swift -o ../.build/check1098
../.build/check1098 | python3 -B app.py --worker | python3 -c '
import json,sys
result=json.load(sys.stdin)
assert list(json.loads(result["fields"]).values()) == ["12345.67","310000.00","","120.00","2500.00",""]
print(result["boxed"])'
swiftc -module-cache-path "$PWD/../.build/modules" FileReader.swift tests/broker/main.swift -o ../.build/checkbroker
../.build/checkbroker | python3 -B app.py --worker | python3 -c '
import json,sys
data=json.load(sys.stdin)
assert data["kind"]=="Consolidated 1099" and data["year"]=="2025"
assert json.loads(data["fields"])["1099-B · Reported net gain or loss"]=="-175.00"
print(data["boxed"])'
