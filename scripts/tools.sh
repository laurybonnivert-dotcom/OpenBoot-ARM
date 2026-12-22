#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
cd cache/dist
shasum -a 256 -c *.sha256
root=$(mktemp -d ../rust.XXXXXX)
for f in *-1.89.0-*.tar.xz; do
    tar xf "$f" -C "$root" --strip-components 2
done
"$root/bin/rustc" -V
"$root/bin/cargo" -V
"$root/lib/rustlib/aarch64-apple-darwin/bin/llvm-objcopy" --version
test ! -e ../toolchain
ln -s "${root##*/}" ../toolchain
