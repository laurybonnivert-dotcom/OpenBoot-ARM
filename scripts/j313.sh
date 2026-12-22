#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
out=$(mktemp -d build/j313.XXXXXX)
echo "$out"
for role in stage0 stage1 assisted; do
    set -- RELEASE=1
    case "$role" in
      stage0) set -- "$@" EXTRA_CFLAGS=-DM1N1_STAGE0 ;;
      stage1) set -- "$@" EXTRA_CFLAGS=-DM1N1_STAGE1 ;;
    esac
    sh scripts/reference.sh "$@" > "$out/$role.log" 2>&1 || { tail -20 "$out/$role.log"; exit 1; }
    src=$(head -1 "$out/$role.log")/m1n1_windows/build
    if [ "$role" = assisted ]; then
        cp "$src/m1n1.macho" "$out/m1n1.macho"
    else
        cp "$src/m1n1.bin" "$out/m1n1-$role.bin"
    fi
done
cd "$out"
if cmp -s m1n1-stage0.bin m1n1-stage1.bin; then exit 1; fi
shasum -a 256 m1n1-*bin m1n1.macho > SHA256SUMS
cat SHA256SUMS
