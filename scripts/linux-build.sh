#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
out=$(mktemp -d build/linux.XXXXXX)
echo "$out"
vm() { sh scripts/lab-vm.sh "$@"; }
guest() { vm shell --workdir /tmp mu -- "$@"; }
vm start mu
guest uname -sm
python3 -B scripts/mu-tree.py >"$out/tree.log"
tree=$(sed -n '/^\//p' "$out/tree.log")
test -f "$tree/Platform/MacBookAirMid2020Pkg/PlatformBuild.py"
# Lima plain mode, no shared directory. Only transfer the archived sources.
guest bash -c 'umask 077; cat > "$HOME/ob-guest-build.sh"' <scripts/guest-build.sh
COPYFILE_DISABLE=1 tar czf - -C "$tree" . | guest bash -c 'bash "$HOME/ob-guest-build.sh"' 2>&1 | tee "$out/guest.log"
fd=$(sed -n 's/^RESULT=//p' "$out/guest.log" |tail -1)
[[ "$fd" =~ ^/home/[a-zA-Z0-9._-]+/openboot\.[A-Za-z0-9]+/mu/Build/MacBookAirMid2020-AARCH64/RELEASE_CLANGPDB/FV/J313MACBOOKAIRMID2020_EFI.fd$ ]]
guest cat "$fd" > "$out/J313_EFI.fd"
test "$(shasum -a 256 "$out/J313_EFI.fd" |awk '{print $1}')" = "$(guest sha256sum "$fd" |awk '{print $1}')"
echo "OK $out/J313_EFI.fd"
