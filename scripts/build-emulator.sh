#!/bin/sh
# Local AArch64-only build for the Mac laboratory. No system-wide installation.
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
archive=cache/uc-src/source.tar.gz
mkdir -p cache/uc-src
if [ ! -f "$archive" ]; then
    curl -fsSL --max-time 120 https://files.pythonhosted.org/packages/b2/1b/b4248aa8422e86de690cf8e85cf8feae4c33405a097d1ebe71570bdaa6f5/unicorn-2.1.4.tar.gz -o "$archive.part"
    mv "$archive.part" "$archive"
fi
echo "00567a70e323f749b419cd86bee4f9115beab7ebba32194581c090cbb7c59cff  $archive" | shasum -a 256 -c -
ninja="$PWD/cache/buildtools/bin/ninja"
if [ ! -x "$ninja" ]; then
    python3 -m pip --disable-pip-version-check install --only-binary=:all: --no-deps --target="$PWD/cache/buildtools" 'ninja==1.13.0'
fi
dest=cache/uc-lab
if [ "${1:-}" = --el2 ]; then dest=cache/uc-el2; fi
if [ "${1:-}" = --irq ]; then dest=cache/uc-irq; fi
if [ "${1:-}" = --timer ]; then dest=cache/uc-timer; fi
if [ "${1:-}" = --ipi ]; then dest=cache/uc-ipi; fi
if [ "${1:-}" = --sgi ]; then dest=cache/uc-sgi; fi
if [ "${1:-}" = --multi ]; then dest=cache/uc-multi; fi
if [ "${1:-}" = --winpe ]; then dest=cache/uc-winpe; fi
if [ ! -d "$dest" ]; then
    mkdir "$dest"
    tar xzf "$archive" --strip-components=1 -C "$dest"
    # On macOS, use Unicorn's existing fallback when the sysctl probe fails.
    # The Linux-oriented CTR_EL0 fallback raises SIGILL on this host.
    sed -i '' 's/^#if defined(__aarch64__)$/#if defined(__aarch64__) \&\& !defined(__APPLE__)/' "$dest/src/qemu/util/cacheinfo.c"
fi
grep -q 'defined(__aarch64__) && !defined(__APPLE__)' "$dest/src/qemu/util/cacheinfo.c"
case "$dest" in
    cache/uc-el2|cache/uc-irq|cache/uc-timer|cache/uc-ipi|cache/uc-sgi|cache/uc-multi|cache/uc-winpe)
        python3 -B scripts/uc_el2.py "$dest" ;;
esac
case "$dest" in
    cache/uc-irq|cache/uc-timer|cache/uc-ipi|cache/uc-sgi|cache/uc-multi|cache/uc-winpe)
        python3 -B scripts/uc_irq.py "$dest" ;;
esac
# The QEMU check targets Makefiles. Ninja escapes colons in volume names.
configure="$dest/src/qemu/configure"
if grep 'source_path.*PWD.*grep' "$configure" | grep -Fq '[[:space:]:]'; then
    sed -i '' '/source_path.*PWD.*grep/s/\[\[:space:\]:\]/[[:space:]]/' "$configure"
fi
# This reduced configure only checks that the command exists, no .pc lookup.
export PKG_CONFIG="$(command -v pkg-config || echo /usr/bin/false)"
export ARCHFLAGS="-arch arm64"
atomic=
if [ "$dest" = cache/uc-multi ] || [ "$dest" = cache/uc-winpe ]; then
    # Le backend Darwin arm64 dispose de CAS 64 bits. Sans ce drapeau
    # le chemin parallèle de STXR finit dans cpu_loop_exit_atomic.
    atomic=-DCMAKE_C_FLAGS=-DCONFIG_ATOMIC64=1
fi
cmake $atomic -S "$dest/src" -B "$dest/out" -G Ninja \
    -DCMAKE_MAKE_PROGRAM="$ninja" -DCMAKE_BUILD_TYPE=Release \
    -DUNICORN_ARCH=aarch64 -DUNICORN_BUILD_TESTS=OFF -DUNICORN_INSTALL=OFF \
    -DUNICORN_LEGACY_STATIC_ARCHIVE=OFF -DBUILD_SHARED_LIBS=ON
grep -q '^#define HOST_AARCH64 1' "$dest/out/config-host.h"
cmake --build "$dest/out" --target unicorn -j4
