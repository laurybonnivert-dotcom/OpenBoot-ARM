#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
bin="$1/MU_BASECORE/BaseTools/Source/C"
make -C "$bin" -j4 HOST_ARCH=AARCH64 >build/mu-make.log 2>&1
bin="$bin/bin"
out=$(sh scripts/madt.sh "$1" "${2:-j313}")
echo "$out"
python3 -B scripts/check-acpi.py "$out" "${2:-j313}"
for name in madt pptt gtdt; do
    "$bin/GenSec" -s EFI_SECTION_RAW -o "$out/$name.sec" "$out/$name.aml"
done
"$bin/GenFfs" -t EFI_FV_FILETYPE_FREEFORM -g d1430d86-24a4-4c2f-8f22-d24376e2e888 -i "$out/madt.sec" -i "$out/pptt.sec" -o "$out/cpu.ffs"
"$bin/GenFfs" -t EFI_FV_FILETYPE_FREEFORM -g a57bccf6-0ca5-439a-b8a6-eb40ff035827 -i "$out/gtdt.sec" -o "$out/timers.ffs"
"$bin/GenFv" -b 0x1000 -n 16 -f "$out/cpu.ffs" -f "$out/timers.ffs" -o "$out/lab.fv"
python3 -B scripts/check-acpi.py "$out" "${2:-j313}"
"$bin/VolInfo" "$out/lab.fv" >"$out/volinfo.txt"
