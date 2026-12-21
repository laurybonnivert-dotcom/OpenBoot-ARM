#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
sh scripts/build.sh
for test in tests/test_profile.py tests/test_m1n1.py audit/test_windows.py; do
    python3 -B "$test" -v
done
