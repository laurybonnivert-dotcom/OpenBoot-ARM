#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
inc="${1:?Indiquer le répertoire Mu}/MU_BASECORE/MdePkg/Include"
out=$(mktemp -d build/efi-probe.XXXXXX)
llvm=cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin
clang --target=aarch64-pc-windows-msvc -ffreestanding -fshort-wchar -O2 \
    -Wall -Werror -mgeneral-regs-only -fno-stack-protector -I"$inc" -I"$inc/AArch64" \
    -c port/acpi_probe.c -o "$out/probe.obj"
"$llvm/rust-lld" -flavor link /machine:arm64 /subsystem:efi_application /entry:EfiMain \
    /nodefaultlib /timestamp:0 /base:0x1000000 "/out:$out/probe.efi" "$out/probe.obj"
tables=${2:?Indiquer le répertoire ACPI t6040-lab}
bin="$1/MU_BASECORE/BaseTools/Source/C/bin"
"$bin/GenSec" -s EFI_SECTION_PE32 -o "$out/probe.sec" "$out/probe.efi"
"$bin/GenFfs" -t EFI_FV_FILETYPE_APPLICATION -g 28ae7b5b-0391-4170-9baa-0b713519a364 \
    -i "$out/probe.sec" -o "$out/probe.ffs"
"$bin/GenFv" -b 0x1000 -n 16 -f "$tables/cpu.ffs" -f "$tables/timers.ffs" \
    -f "$out/probe.ffs" -o "$out/diagnostic.fv"
"$bin/VolInfo" "$out/diagnostic.fv" >"$out/volinfo.txt"
echo "$out/probe.efi"
