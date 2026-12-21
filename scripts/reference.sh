#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
super=c507c8d00f6617a47814d6ce76a798342e3279f7
pin=57541fa9930776f68beefdf5470b7ac2a25faf73
test "$(git -C upstream/windows-on-m1 rev-parse "$super:m1n1_windows")" = "$pin"
out=$(mktemp -d build/ref.XXXXXX)
echo "$out"
mkdir "$out/m1n1_windows"
git -C upstream/windows-on-m1 archive "$super" drivers/apple-agx/shared > "$out/headers.tar"
tar xf "$out/headers.tar" -C "$out"
git -C upstream/paulsmir/m1n1_windows archive "$pin" > "$out/source.tar"
tar xf "$out/source.tar" -C "$out/m1n1_windows"
cd "$out/m1n1_windows"
export CARGO_NET_OFFLINE=true M1N1_VERSION_TAG="$pin"
make -j4 TOOLCHAIN=/usr/bin/ LLDDIR=/usr/bin/ ARCH=aarch64-linux-gnu "$@"
