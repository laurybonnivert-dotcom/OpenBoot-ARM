#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
inc="${1:?Indiquer le répertoire Mu}/MU_BASECORE/MdePkg/Include"
out=$(mktemp -d build/mu-probe.XXXXXX)
llvm=cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin
compile() {
    clang --target=aarch64-pc-windows-msvc -ffreestanding -fshort-wchar -O2 \
    -Wall -Werror -mgeneral-regs-only -fno-stack-protector -DOB_MU_LAB \
    -I"$inc" -I"$inc/AArch64" -c "$@"
}
case "${2:-}" in
    '') compile port/acpi_probe.c -o "$out/probe.obj"
        set -- "$out/probe.obj" ;;
    --sgi|--sgi-live)
        flags=
        if [ "$2" = --sgi-live ]; then flags=-DOB_LIVE; fi
        compile -DOB_GIC42 -DOB_MU_IRQ port/acpi_probe.c -o "$out/probe.obj"
        compile $flags -I"$1/Common/TIANO/EmbeddedPkg/Include" port/sgi_probe.c -o "$out/irq.obj"
        set -- "$out/probe.obj" "$out/irq.obj" ;;
    --irq|--irq-delay|--irq-dist|--irq-dist-delay|--irq-dist42|--irq-dist42-delay|--irq-dist42-icc|--irq-dist42-icc-delay|--irq-dist42-v3|--irq-dist42-v3-delay|--xhci|--xhci-delay|--xhci-masked|--xhci-hid)
        flags=
        case "$2" in *-delay) flags=-DOB_IRQ_DELAY ;; esac
        case "$2" in --irq-dist*) flags="$flags -DOB_IRQ_DIST" ;; esac
        case "$2" in --irq-dist42*) flags="$flags -DOB_GIC42" ;; esac
        case "$2" in --irq-dist42-icc*) flags="$flags -DOB_ICC" ;; esac
        case "$2" in --irq-dist42-v3*) flags="$flags -DOB_ICC -DOB_GICV3" ;; esac
        case "$2" in --xhci*) flags="$flags -DOB_IRQ_DIST -DOB_GIC42 -DOB_ICC -DOB_GICV3 -DOB_XHCI" ;; esac
        case "$2" in --xhci-hid) flags="$flags -DOB_HID" ;; esac
        case "$2" in --xhci-masked) flags="$flags -DOB_XHCI_MASKED" ;; esac
        compile $flags -DOB_MU_IRQ port/acpi_probe.c -o "$out/probe.obj"
        compile $flags -I"$1/Common/TIANO/EmbeddedPkg/Include" port/irq_probe.c -o "$out/irq.obj"
        set -- "$out/probe.obj" "$out/irq.obj" ;;
    --psci|--recovery|--parallel|--active|--halt|--load|--smp-gic|--timer-load|--timer-watch|--failover|--command)
        option=-DOB_MU_PSCI
        if [ "$2" = --halt ]; then option=-DOB_HALT; fi
        timer=
        acpi=
        if [ "$2" = --smp-gic ]; then
            timer="-DOB_TIMER_LOAD -DOB_SMP_GIC"
            acpi=-DOB_GIC42
        fi
        if [ "$2" = --timer-load ]; then timer=-DOB_TIMER_LOAD; fi
        if [ "$2" = --failover ]; then timer="-DOB_TIMER_LOAD -DOB_TIMER_WATCH -DOB_FAILOVER"; fi
        if [ "$2" = --command ]; then
            timer="-DOB_TIMER_LOAD -DOB_TIMER_WATCH -DOB_FAILOVER -DOB_COMMAND"
        fi
        if [ "$2" = --timer-watch ]; then timer="-DOB_TIMER_LOAD -DOB_TIMER_WATCH"; fi
        if [ "$2" = --load ] || [ -n "$timer" ]; then option=-DOB_LOAD; fi
        if [ "$2" = --active ]; then option=-DOB_ACTIVE; fi
        if [ "$2" = --parallel ]; then option=-DOB_PARALLEL; fi
        if [ "$2" = --recovery ]; then option=-DOB_RECOVERY; fi
        asm="$1/MU_BASECORE/MdePkg/Library/ArmSmcLib/AArch64/ArmSmc.S"
        test "$(shasum -a 256 "$asm" | cut -d' ' -f1)" = 41421ccf4cbc1bfcf228f4f2f39015fe38161e8f6d879a5765c95ec3010c8d5c
        # Remplacer uniquement la directive de symbole MSVC par celle de Clang COFF.
        compile -DASM_MACRO_LIB_H_ '-DASM_FUNC(name)=.globl name ; name:' "$asm" -o "$out/smc.obj"
        compile $acpi -DOB_MU_PSCI port/acpi_probe.c -o "$out/probe.obj"
        compile "$option" $timer port/psci_probe.c -o "$out/psci.obj"
        if [ "$option" = -DOB_LOAD ]; then
            compile $timer port/mu_load.S -o "$out/load.obj"
            set -- "$out/probe.obj" "$out/psci.obj" "$out/smc.obj" "$out/load.obj"
        else
            set -- "$out/probe.obj" "$out/psci.obj" "$out/smc.obj"
        fi ;;
    *) exit 2 ;;
esac
"$llvm/rust-lld" -flavor link /machine:arm64 /subsystem:efi_application /entry:EfiMain \
    /nodefaultlib /timestamp:0 /base:0x9fb000000 "/out:$out/probe.efi" "$@"
echo "$out/probe.efi"
