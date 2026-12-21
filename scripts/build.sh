#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
for target in aarch64-none-elf aarch64-pc-windows-msvc; do
    clang --target="$target" -ffreestanding -Wall -Werror -c port/profile.c -o "build/$target.o"
done
file build/*.o
clang -dynamiclib port/profile.c -o build/profile.dylib
