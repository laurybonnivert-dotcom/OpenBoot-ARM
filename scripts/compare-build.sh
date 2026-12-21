#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
out=$(mktemp -d build/compare.XXXXXX)
echo "$out"
git init -q --bare "$out/graph.git"
for name in nt asahi paul; do
    case "$name" in
      nt) repo=NT-for-ASi/m1n1_windows; rev=6dcca4760cd5b1634f3b52f8f741322d6866d991 ;;
      asahi) repo=AsahiLinux/m1n1; rev=1c6e5d8914628250709350418546f6bdc426f8cd ;;
      paul) repo=paulsmir/m1n1_windows; rev=57541fa9930776f68beefdf5470b7ac2a25faf73 ;;
    esac
    git -C "$out/graph.git" fetch -q --no-tags "../../../upstream/$repo" "$rev:refs/heads/$name"
    if [ "$name" != paul ]; then
        mkdir "$out/$name"
        git -C "upstream/$repo" archive "$rev" > "$out/$name.tar"
        tar xf "$out/$name.tar" -C "$out/$name"
        M1N1_VERSION_TAG="$rev" make -C "$out/$name" -j4 TOOLCHAIN=/usr/bin/ LLDDIR=/usr/bin/ ARCH=aarch64-linux-gnu build/aic.o build/chickens.o build/pcie.o build/smp.o
    fi
done
cd "$out/graph.git"
for pair in paul:nt paul:asahi nt:asahi; do
    a=${pair%:*}
    b=${pair#*:}
    echo "$pair"
    git merge-base "$a" "$b"
    git rev-list --left-right --count "$a...$b"
done
