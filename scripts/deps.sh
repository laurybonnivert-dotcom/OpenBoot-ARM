#!/bin/sh
# Fetch only. No shell profile changes, no privileged install.
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
export GIT_TERMINAL_PROMPT=0
repo=upstream/rafalh/rust-fatfs
url=https://github.com/rafalh/rust-fatfs.git
if [ ! -e "$repo" ]; then git clone --no-checkout "$url" "$repo"; fi
test "$(git -C "$repo" remote get-url origin)" = "$url"
git -C "$repo" cat-file -e '4eccb50d011146fbed20e133d33b22f3c27292e7^{commit}'
mkdir -p cache/dist
cd cache/dist
download() {
    curl --proto '=https' --proto-redir '=https' -fLsS --retry 2 -o "$2.part" "$1"
    mv "$2.part" "$2"
}
base=https://static.rust-lang.org/dist
for pkg in rustc-1.89.0-aarch64-apple-darwin cargo-1.89.0-aarch64-apple-darwin rust-std-1.89.0-aarch64-apple-darwin rust-std-1.89.0-aarch64-unknown-none-softfloat llvm-tools-1.89.0-aarch64-apple-darwin; do
    file="$pkg.tar.xz"
    download "$base/$file.sha256" "$file.sha256"
    hash=$(awk 'NR==1 {print $1}' "$file.sha256")
    echo "$hash" | grep -Eq '^[0-9a-f]{64}$'
    if [ ! -f "$file" ] || ! echo "$hash  $file" | shasum -a 256 -c - 2>/dev/null; then
        download "$base/$file" "$file"
        echo "$hash  $file" | shasum -a 256 -c -
    fi
done
for pkg in bitflags-2.9.3 log-0.4.27 uuid-1.17.0; do
    download "https://static.crates.io/crates/${pkg%-*}/$pkg.crate" "$pkg.crate"
done
git -C ../../upstream/paulsmir/m1n1_windows show 57541fa9930776f68beefdf5470b7ac2a25faf73:rust/Cargo.lock | awk '/^name = /{n=$3;gsub(/"/,"",n)} /^version = /{v=$3;gsub(/"/,"",v)} /^checksum = /{gsub(/"/,"",$3);print $3 "  " n "-" v ".crate"}' > crates.sha256
shasum -a 256 -c crates.sha256
echo "Dépendances téléchargées et empreintes vérifiées."
