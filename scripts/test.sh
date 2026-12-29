#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
sh scripts/build.sh
keys=$(mktemp -d build/test-keys.XXXXXX)
trap 'rm -f "$keys/test" "$keys/interactive"; rmdir "$keys"' EXIT
cc -std=c11 -O2 -Wall -Wextra -Werror tests/test_winpe_keys.c -o "$keys/test"
"$keys/test"
cc -std=c11 -O2 -Wall -Wextra -Werror tests/test_winpe_interactive.c -o "$keys/interactive"
"$keys/interactive"
for test in tests/test_profile.py tests/test_m1n1.py tests/test_mu_media.py tests/test_winpe_console.py tests/test_winpe_terminal.py tests/test_winpe_hid.py tests/test_mu_xhci.py tests/test_mu_keyboard.py audit/test_windows.py; do
    python3 -B "$test" -v
done
