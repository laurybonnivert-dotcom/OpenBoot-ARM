#!/bin/bash
# Reconstruction hors ligne dans la VM de référence existante. Aucune installation.
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
uart=
high=
if [ "${1:-}" = --uart ]; then uart=--uart; shift; fi
if [ "${1:-}" = --gic42 ]; then high=--gic42; shift; fi
tree=${1:-build/mu.anrejl4x}
ref=${2:-build/linux.BGpRRr}
guest() { sh scripts/lab-vm.sh shell --workdir /tmp mu -- "$@"; }
base=$(sed -n 's/^Workspace //p' "$ref/guest.log" | head -1)
[[ "$base" =~ ^/home/[a-zA-Z0-9._-]+/openboot\.[A-Za-z0-9]+$ ]]
out=$(python3 -B scripts/mu_profile.py "$tree" $uart $high)
echo "$out"
(
  cd "$out/overlay"
  find Platform Silicon -type f | LC_ALL=C sort | while read -r name; do
    shasum -a 256 "$name"
  done
) > "$out/overlay.sha256"
(
  cd "$tree"
  awk '{print $2}' "$out/overlay.sha256" | while read -r name; do
    shasum -a 256 "$name"
  done
) > "$out/original.sha256"
cp scripts/mu-guest.sh "$out/"
COPYFILE_DISABLE=1 tar czf - -C "$out" overlay original.sha256 overlay.sha256 mu-guest.sh |
  guest bash -c 'set -eu; cd "$(mktemp -d "$HOME/oblab.XXXXXX")"; tar xzf -; bash mu-guest.sh "$1"' ob "$base" 2>&1 | tee "$out/guest.log"
fd=$(sed -n 's/^RESULT=//p' "$out/guest.log" | tail -1)
[[ "$fd" =~ ^/home/[a-zA-Z0-9._-]+/oblab\.[A-Za-z0-9]+/mu/Build/MacBookAirMid2020-AARCH64/RELEASE_CLANGPDB/FV/J313MACBOOKAIRMID2020_EFI.fd$ ]]
guest cat "$fd" > "$out/J614s-lab.fd"
test "$(shasum -a 256 "$out/J614s-lab.fd" | awk '{print $1}')" = "$(guest sha256sum "$fd" | awk '{print $1}')"
echo "Compilation terminée dans $out"
