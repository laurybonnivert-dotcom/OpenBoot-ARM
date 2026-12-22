#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
tree=${1:?passer le dossier Mu extrait}
case ${2:-j313} in
  j313) out=$(mktemp -d build/madt.XXXXXX) ;;
  t6040-lab) out=$(mktemp -d build/t6040-acpi.XXXXXX) ;;
  *) exit 2 ;;
esac
echo "$out"
apple="$tree/Silicon/Apple"
family="$apple/T810XFamilyPkg"
inc="$tree/MU_BASECORE/MdePkg/Include"
for key in PcdArmArchTimerIntrNum PcdArmArchTimerVirtIntrNum PcdCoreCount PcdGicDistributorBase PcdGicRedistributorsBase PcdAcpiDefaultOemRevision PcdAcpiDefaultCreatorRevision; do
    value=$(awk -F'|' -v k=".$key" '$1 ~ ("[.]" substr(k,2) "$") {split($2,a," "); print a[1]}' "$family/T810XFamilyPkg.dsc.inc" "$apple/AppleSiliconPkg/AppleSiliconPkg.dsc.inc" |sort -u)
    printf '#define _PCD_VALUE_%s %s\n' "$key" "$value"
done > "$out/values.h"
if [ "${2:-j313}" = t6040-lab ]; then
    python3 -B scripts/topology.py "$tree" "$out"
fi
for table in madt pptt gtdt; do
case $table in
  madt) sourcefile=$family/AcpiTables/MADT_Static.aslc ;;
  pptt) sourcefile=$family/AcpiTables/PPTT.aslc ;;
  gtdt) sourcefile=$apple/AppleSiliconPkg/AcpiTables/GTDT.aslc ;;
esac
if [ -f "$out/$table.aslc" ]; then sourcefile="$out/$table.aslc"; fi
clang -target aarch64-none-elf -ffreestanding -fshort-wchar -fno-common -I"$inc" -I"$inc/AArch64" -I"$tree/Common/TIANO/EmbeddedPkg/Include" -I"$apple/AppleSiliconPkg/Include" -include Uefi.h -include "$out/values.h" -x c -c "$sourcefile" -o "$out/$table.o"
llvm=cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin
"$llvm/llvm-objcopy" --dump-section .data="$out/$table.raw" "$out/$table.o"
done
