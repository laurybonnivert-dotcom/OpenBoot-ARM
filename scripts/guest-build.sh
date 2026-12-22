#!/bin/bash
# Only run inside a fresh Ubuntu ARM64 VM. Input is a tar stream.
set -euo pipefail
test "$(uname -sm)" = "Linux aarch64"
test "$(systemd-detect-virt --vm)" != none
. /etc/os-release
test "$ID:$VERSION_ID" = ubuntu:24.04
work=$(mktemp -d "$HOME/openboot.XXXXXX")
echo "Workspace $work"
mkdir "$work/mu"
cd "$work/mu"
tar xzf -
test -f Platform/MacBookAirMid2020Pkg/PlatformBuild.py
sudo -n apt-get update
sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends uuid-dev clang llvm lld gcc g++ binutils gcc-aarch64-linux-gnu binutils-aarch64-linux-gnu acpica-tools nasm bison flex python3 python3-venv python3-pip git ca-certificates make curl cpio zstd device-tree-compiler
python3 -m venv "$work/venv"
source "$work/venv/bin/activate"
python -m pip install -r pip-requirements.txt 'setuptools<81' wheel
export CLANGPDB_BIN=/usr/lib/llvm-18/bin/ CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-
export EDK_TOOLS_BIN="$PWD/MU_BASECORE/BaseTools/Source/C/bin"
make -C MU_BASECORE/BaseTools/Source/C -j4 HOST_ARCH=AARCH64
export PATH="$EDK_TOOLS_BIN:$PATH"
# Use the freshly compiled native tools in this disposable copy.
mv MU_BASECORE/BaseTools/Bin/basetoolsbin_ext_dep.yaml "$work/"
platform=Platform/MacBookAirMid2020Pkg/PlatformBuild.py
stuart_update -c "$platform" TOOL_CHAIN_TAG=CLANGPDB
stuart_build -c "$platform" TOOL_CHAIN_TAG=CLANGPDB TARGET=RELEASE 'BLD_*_AIC_BUILD=FALSE' 'BLD_*_J313_AGX_G2_PROFILE=FALSE'
fd="$PWD/Build/MacBookAirMid2020-AARCH64/RELEASE_CLANGPDB/FV/J313MACBOOKAIRMID2020_EFI.fd"
test -s "$fd"
sha256sum "$fd"
printf 'RESULT=%s\n' "$fd"
