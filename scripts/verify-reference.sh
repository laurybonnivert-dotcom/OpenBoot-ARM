#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
root=$PWD
cd "${1:?Indiquer le répertoire build/ref.xxxxxx}/m1n1_windows/build"
file m1n1.elf m1n1-raw.elf m1n1.macho
shasum -a 256 -c "$root/audit/reference.sha256"
