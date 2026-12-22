#!/bin/bash
# Invité Ubuntu ARM64 seulement. Conserver intégralement le témoin J313.
set -euo pipefail
test "$(uname -sm)" = "Linux aarch64"
base=${1:?}
test "$(dirname "$base")" = "$HOME"
test -f "$base/venv/bin/activate"
work=$PWD
fd=Build/MacBookAirMid2020-AARCH64/RELEASE_CLANGPDB/FV/J313MACBOOKAIRMID2020_EFI.fd
test "$(sha256sum "$base/mu/$fd" | awk '{print $1}')" = 05ff7b323099356e60f9b04de32220da1c26a482160a23814c45d01c6f70de8c
(cd "$base/mu" && sha256sum -c "$work/original.sha256")
mkdir mu
tar -C "$base/mu" --exclude=./Build -cf - . | tar -C mu -xf -
cp -R overlay/. mu/
cd mu
sha256sum -c "$work/overlay.sha256"
source "$base/venv/bin/activate"
export CLANGPDB_BIN=/usr/lib/llvm-18/bin/ CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-
export EDK_TOOLS_BIN="$PWD/MU_BASECORE/BaseTools/Source/C/bin"
export PATH="$EDK_TOOLS_BIN:$PATH"
test ! -e "$fd"
stuart_build -c Platform/MacBookAirMid2020Pkg/PlatformBuild.py TOOL_CHAIN_TAG=CLANGPDB TARGET=RELEASE 'BLD_*_AIC_BUILD=FALSE' 'BLD_*_J313_AGX_G2_PROFILE=FALSE'
test -s "$fd"
sha256sum "$fd"
printf 'RESULT=%s\n' "$PWD/$fd"
