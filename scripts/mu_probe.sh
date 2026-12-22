#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
inc="${1:?Indiquer le répertoire Mu}/MU_BASECORE/MdePkg/Include"
out=$(mktemp -d build/mu-probe.XXXXXX)
llvm=cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin
clang --target=aarch64-pc-windows-msvc -ffreestanding -fshort-wchar -O2 \
    -Wall -Werror -mgeneral-regs-only -fno-stack-protector -DOB_MU_LAB \
    -I"$inc" -I"$inc/AArch64" -c port/acpi_probe.c -o "$out/probe.obj"
"$llvm/rust-lld" -flavor link /machine:arm64 /subsystem:efi_application /entry:EfiMain \
    /nodefaultlib /timestamp:0 /base:0x9fb000000 "/out:$out/probe.efi" "$out/probe.obj"
echo "$out/probe.efi"
