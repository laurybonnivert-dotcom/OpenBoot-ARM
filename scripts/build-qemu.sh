#!/bin/sh
# macOS ARM64. Download missing inputs only with --fetch. No installation.
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
test -x cache/buildtools/bin/ninja
test -f /opt/homebrew/lib/pkgconfig/glib-2.0.pc
root=cache/qemu-lab
mkdir -p "$root"
profile=current
graphics=--disable-pixman
jobs=6
if [ "${1:-}" = --hid ]; then
    profile=hid
    graphics=--enable-pixman
    jobs=3
    test -f /opt/homebrew/lib/pkgconfig/pixman-1.pc
    shift
fi
if [ -x "$root/$profile/out/qemu-system-aarch64" ]; then
    exec "$root/$profile/out/qemu-system-aarch64" --version
fi
test ! -e "$root/$profile" && test ! -L "$root/$profile" || exit 1
fetch() {
    file=${1##*/}
    if [ ! -f "$root/$file" ]; then
        curl -fsSL --max-time 480 "$1" -o "$root/$file.part"
        mv "$root/$file.part" "$root/$file"
    fi
}
if [ "${1:-}" = --fetch ]; then
    fetch https://download.qemu.org/qemu-11.2.0.tar.xz
    fetch https://mirrors.edge.kernel.org/pub/software/utils/dtc/dtc-1.8.1.tar.xz
    fetch https://distfiles.ariadne.space/pkgconf/pkgconf-3.0.11.tar.xz
    python3.13 -m pip --disable-pip-version-check download --only-binary=:all: --no-deps \
        --dest "$root" setuptools==80.9.0 pip==25.2 wheel==0.45.1
fi
(cd "$root" && shasum -a 256 -c ../../audit/qemu-deps.sha256)
work=$(mktemp -d "$root/tool.XXXXXX")
echo "$work"
tar xf "$root/pkgconf-3.0.11.tar.xz" -C "$work"
tar xf "$root/qemu-11.2.0.tar.xz" -C "$work"
src="$work/qemu-11.2.0"
mkdir "$src/subprojects/dtc"
tar xf "$root/dtc-1.8.1.tar.xz" -C "$src/subprojects/dtc" --strip-components=1
while read -r hash file; do
    case "$file" in *.whl) cp "$root/$file" "$src/python/wheels/" ;; esac
done < audit/qemu-deps.sha256
(cd "$work/pkgconf-3.0.11" && sh configure --disable-shared --enable-static && make -j4 pkgconf) >"$work/pkg.log" 2>&1
# Preserve the logical path to avoid Python rejecting the colon in the SSD name.
sed -i '' 's|mkvenv.py" create pyvenv|mkvenv.py" create "$PWD/pyvenv"|' "$src/configure"
aliasdir=$(mktemp -d /tmp/obq.XXXXXX)
ln -s "$PWD/cache" "$aliasdir/cache"
trap 'unlink "$aliasdir/cache"; rmdir "$aliasdir"' EXIT
(
    cd "$aliasdir/$work"
    export PKG_CONFIG="$PWD/pkgconf-3.0.11/pkgconf" PKG_CONFIG_PATH=/opt/homebrew/lib/pkgconfig
    export PATH="$aliasdir/cache/buildtools/bin:$PATH"
    mkdir out
    cd out
    sh ../qemu-11.2.0/configure --python=/opt/homebrew/bin/python3.13 \
        --target-list=aarch64-softmmu --disable-download --disable-docs \
        --without-default-features "$graphics" --enable-tcg --enable-fdt=internal --disable-rust \
        --disable-werror --disable-tools --disable-guest-agent --disable-plugins \
        --ninja="$aliasdir/cache/buildtools/bin/ninja" >../configure.log 2>&1
    ninja -j"$jobs" qemu-system-aarch64 >../compile.log 2>&1
    ./qemu-system-aarch64 --version
)
ln -s "$(basename "$work")" "$root/$profile"
