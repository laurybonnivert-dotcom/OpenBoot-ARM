#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
tree=${1:?Indiquer le répertoire Mu 4ce521db assemblé}
if [ -n "${OB_MU_SOURCE:-}" ] && [ -z "${OB_MU_FD:-}" ]; then
    echo "OB_MU_SOURCE exige le FD témoin OB_MU_FD" >&2
    exit 2
fi
if [ -n "${OB_MU_UART:-}" ] && [ -z "${OB_MU_FD:-}" ]; then
    echo "OB_MU_UART exige le FD témoin OB_MU_FD" >&2
    exit 2
fi
if [ -n "${OB_MU_HALT:-}" ] && [ -z "${OB_MU_ACTIVE:-}" ]; then
    echo "OB_MU_HALT exige le profil témoin OB_MU_ACTIVE" >&2
    exit 2
fi
if [ -n "${OB_MU_ACTIVE:-}" ] && [ -z "${OB_MU_PENDING:-}" ]; then
    echo "OB_MU_ACTIVE exige le profil témoin OB_MU_PENDING" >&2
    exit 2
fi
if [ -n "${OB_MU_PENDING:-}" ] && [ -z "${OB_MU_SMP:-}" ]; then
    echo "OB_MU_PENDING exige le profil témoin OB_MU_SMP" >&2
    exit 2
fi
if [ -n "${OB_MU_SMP:-}" ] && [ -z "${OB_MU_STOP:-}" ]; then
    echo "OB_MU_SMP exige le profil témoin OB_MU_STOP" >&2
    exit 2
fi
if [ -n "${OB_MU_STOP:-}" ] && [ "${OB_MU_RETRY:-0}" != 1 ]; then
    echo "OB_MU_STOP exige OB_MU_RETRY=1" >&2
    exit 2
fi
if [ "${OB_MU_RETRY:-0}" = 1 ]; then
    if [ -z "${OB_MU_UART:-}" ] || [ -z "${2:-}" ] || [ ! -f cache/uc-el2/out/libunicorn.2.dylib ]; then
        echo "OB_MU_RETRY exige OB_MU_UART, la référence m1n1 et sh scripts/build-emulator.sh --el2" >&2
        exit 2
    fi
fi
sh scripts/test.sh
python3 -B tests/test_contract.py
python3 -B tests/test_upstream_irq.py -v
python3 -B tests/test_upstream_status.py -v
run=$(mktemp -d build/regression.XXXXXX)
for profile in j313 t6040-lab; do
    sh scripts/acpi-volume.sh "$tree" "$profile" >"$run/$profile.log"
    cat "$run/$profile.log"
    out=$(head -1 "$run/$profile.log")
    case "$profile" in
        j313)
            (cd "$out" && shasum -a 256 -c ../../audit/acpi.sha256)
            j313=$out
            python3 -B tests/test_acpi.py "$out" ;;
        t6040-lab)
            (cd "$out" && shasum -a 256 -c ../../audit/t6040-acpi.sha256)
            python3 -B tests/test_topology.py "$out"
            python3 -B tests/test_affinity.py "$out"
            if [ -n "${2:-}" ]; then
                python3 -B tests/test_arm64.py "$2" "$out" -v
                python3 -B tests/test_mu_stage2.py "$2" -v
                app=$(sh scripts/efi-probe.sh "$tree" "$out")
                echo "$app"
                (cd "$(dirname "$app")" && shasum -a 256 -c ../../audit/efi-probe.sha256)
                python3 -B tests/test_efi.py "$app" "$j313" "$out" -v
            fi
            if [ -n "${OB_MU_FD:-}" ]; then
                python3 -B tests/test_mu_boot.py "$OB_MU_FD" "$out" "$tree" -v
                python3 -B scripts/mu_boot.py "$tree" "$OB_MU_FD" "$j313" "$out"
            fi
            if [ -n "${OB_MU_UART:-}" ]; then
                python3 -B scripts/mu_console.py "$tree" "$OB_MU_UART"
                if [ -n "${2:-}" ]; then
                    python3 -B tests/test_mu_handoff.py "$2" "$tree" "$OB_MU_UART" -v
                    python3 -B scripts/mu_handoff.py "$2" "$tree" "$OB_MU_UART" "$out"
                    python3 -B scripts/mu_stage2.py "$2" "$tree" "$OB_MU_UART" "$out"
                    if [ "${OB_MU_RETRY:-0}" = 1 ]; then
                        OB_UC_EL2=1 python3 -B tests/test_mu_retry.py "$2" -v
                        OB_UC_EL2=1 python3 -B tests/test_mu_remap.py "$2" "$OB_MU_UART" -v
                        OB_UC_EL2=1 python3 -B scripts/mu_retry.py "$2" "$tree" "$OB_MU_UART" "$out"
                        OB_UC_EL2=1 python3 -B scripts/mu_remap.py "$2" "$tree" "$OB_MU_UART" "$out"
                        OB_UC_EL2=1 python3 -B scripts/mu_sync.py "$2" "$tree" "$OB_MU_UART" "$out"
                        if [ -n "${OB_MU_STOP:-}" ]; then
                            OB_UC_EL2=1 python3 -B tests/test_mu_stop.py "$OB_MU_STOP" "$OB_MU_UART" -v
                            OB_UC_EL2=1 python3 -B scripts/mu_stop.py "$OB_MU_STOP" "$tree" "$OB_MU_UART" "$out"
                            OB_UC_EL2=1 python3 -B scripts/mu_recover.py "$OB_MU_STOP" "$tree" "$OB_MU_UART" "$out"
                            OB_UC_EL2=1 python3 -B tests/test_mu_start.py "$OB_MU_STOP" "$OB_MU_UART" -v
                            OB_UC_EL2=1 python3 -B scripts/mu_start.py "$OB_MU_STOP" "$tree" "$OB_MU_UART" "$out"
                            OB_UC_EL2=1 python3 -B tests/test_mu_init.py "$OB_MU_STOP" "$OB_MU_UART" -v
                            OB_UC_EL2=1 python3 -B tests/test_mu_psci.py "$OB_MU_STOP" -v
                            OB_UC_EL2=1 python3 -B tests/test_mu_secondary.py "$OB_MU_STOP" "$OB_MU_UART" -v
                            OB_UC_EL2=1 python3 -B scripts/mu_init.py "$OB_MU_STOP" "$tree" "$OB_MU_UART" "$out"
                            OB_UC_EL2=1 python3 -B tests/test_mu_smc.py "$OB_MU_STOP" "$tree" "$OB_MU_UART" "$out"
                            OB_UC_EL2=1 python3 -B tests/test_mu_smc.py "$OB_MU_STOP" "$tree" "$OB_MU_UART" "$out" --stalled
                            if [ -n "${OB_MU_SMP:-}" ]; then
                                OB_UC_EL2=1 python3 -B tests/test_mu_fence.py "$OB_MU_SMP" -v
                                OB_UC_EL2=1 python3 -B tests/test_mu_smc.py "$OB_MU_SMP" "$tree" "$OB_MU_UART" "$out" --recovery
                                OB_UC_EL2=1 python3 -B tests/test_mu_smc.py "$OB_MU_SMP" "$tree" "$OB_MU_UART" "$out" --recovery --stalled
                                if [ -n "${OB_MU_PENDING:-}" ]; then
                                    OB_UC_EL2=1 python3 -B tests/test_mu_pending.py "$OB_MU_PENDING" -v
                                    OB_UC_EL2=1 python3 -B tests/test_mu_parallel.py "$OB_MU_PENDING" "$tree" "$OB_MU_UART" "$out"
                                    OB_UC_EL2=1 python3 -B tests/test_mu_parallel.py "$OB_MU_PENDING" "$tree" "$OB_MU_UART" "$out" --late
                                    if [ -n "${OB_MU_ACTIVE:-}" ]; then
                                        OB_UC_EL2=1 python3 -B tests/test_mu_admission.py "$OB_MU_ACTIVE" -v
                                        for mode in normal admitted publishing silent race; do
                                            OB_UC_EL2=1 python3 -B tests/test_mu_active.py "$mode" "$OB_MU_ACTIVE" "$tree" "$OB_MU_UART" "$out"
                                        done
                                        if [ -n "${OB_MU_HALT:-}" ]; then
                                            OB_UC_EL2=1 python3 -B tests/test_mu_retire.py "$OB_MU_HALT" -v
                                            for mode in publishing silent unconfirmed; do
                                                OB_UC_EL2=1 python3 -B tests/test_mu_halt.py "$mode" "$OB_MU_HALT" "$tree" "$OB_MU_UART" "$out"
                                            done
                                            OB_UC_EL2=1 python3 -B tests/test_mu_load.py "${OB_LOAD_SECONDS:-5}" "$OB_MU_HALT" "$tree" "$OB_MU_UART" "$out"
                                            OB_UC_EL2=1 python3 -B tests/test_mu_stall.py "$OB_MU_HALT" "$tree" "$OB_MU_UART" "$out"
                                        fi
                                    fi
                                fi
                            fi
                        fi
                    fi
                fi
            fi
            if [ "${OB_QEMU:-0}" = 1 ]; then
                python3 -B scripts/qemu-acpi.py "$tree" "$out"
                python3 -B scripts/qemu-smp.py "$out"
                python3 -B scripts/qemu-parallel.py
            fi ;;
    esac
done
python3 -B tests/test_pcie.py
python3 -B tests/test_iommu.py
python3 -B tests/test_vm_acpi.py
if [ -n "${OB_MU_RENDEZVOUS:-}" ]; then
    python3 -B tests/test_rendezvous.py -v
    OB_UC_EL2=1 python3 -B tests/test_rendezvous_el2.py "$OB_MU_RENDEZVOUS" -v
    if [ -n "${OB_MU_HALT:-}" ]; then
        for mode in normal publishing silent unconfirmed switch; do
            sleep 2
            OB_UC_EL2=1 python3 -B tests/test_mu_combined.py "$mode" "$OB_MU_RENDEZVOUS" "$tree" "$OB_MU_UART" "$out"
        done
    fi
fi
if [ -n "${OB_MU_QUARANTINE:-}" ]; then
    OB_UC_EL2=1 python3 -B tests/test_rv_quarantine.py "$OB_MU_QUARANTINE" -v
    if [ -n "${OB_MU_HALT:-}" ]; then
        sleep 2
        OB_UC_EL2=1 python3 -B tests/test_mu_combined.py quarantine "$OB_MU_QUARANTINE" "$tree" "$OB_MU_UART" "$out"
    fi
fi
if [ -n "${OB_MU_PSCI_PARALLEL:-}" ]; then
    OB_UC_EL2=1 python3 -B tests/psci_overlap.py "$OB_MU_PSCI_PARALLEL" -v
    if [ -n "${OB_MU_HALT:-}" ]; then
        sleep 2
        OB_UC_EL2=1 python3 -B tests/test_mu_combined.py parallel "$OB_MU_PSCI_PARALLEL" "$tree" "$OB_MU_UART" "$out"
    fi
fi
if [ -n "${OB_MU_PSCI_INFLIGHT:-}" ]; then
    OB_UC_EL2=1 python3 -B tests/psci_overlap.py "$OB_MU_PSCI_INFLIGHT" --inflight -v
    if [ -n "${OB_MU_HALT:-}" ]; then
        sleep 2
        OB_UC_EL2=1 python3 -B tests/test_mu_combined.py inflight "$OB_MU_PSCI_INFLIGHT" "$tree" "$OB_MU_UART" "$out"
    fi
fi
if [ -n "${OB_MU_RV_MIXED:-}" ]; then
    OB_UC_EL2=1 python3 -B tests/test_rv_quarantine.py "$OB_MU_RV_MIXED" --mixed -v
    if [ -n "${OB_MU_HALT:-}" ]; then
        sleep 2
        OB_UC_EL2=1 python3 -B tests/test_mu_mixed.py "${OB_MIXED_SECONDS:-5}" "$OB_MU_RV_MIXED" "$tree" "$OB_MU_UART" "$out"
    fi
fi
if [ -n "${OB_MU_AIC_RELAY:-}" ]; then
    OB_UC_EL2=1 python3 -B tests/test_aic_controller.py "$OB_MU_AIC_RELAY" -v
    if [ -n "${OB_MU_UART:-}" ]; then
        OB_UC_EL2=1 python3 -B tests/test_mu_relay.py "$OB_MU_AIC_RELAY" "$tree" "$OB_MU_UART"
    fi
fi
if [ -n "${OB_MU_HV_IRQ:-}" ]; then
    OB_UC_EL2=irq python3 -B tests/test_hv_irq.py "$OB_MU_HV_IRQ" "$tree" \
        "${OB_MU_UART:?OB_MU_HV_IRQ exige le FD UART}" "$out"
fi
if [ -n "${OB_MU_HV_TIMER:-}" ]; then
    OB_UC_EL2=timer python3 -B tests/test_hv_timer.py "$OB_MU_HV_TIMER" "$tree" \
        "${OB_MU_UART:?OB_MU_HV_TIMER exige le FD UART}" "$out"
fi
if [ -n "${OB_MU_DIST:-}" ]; then
    OB_UC_EL2=timer python3 -B tests/test_window_smp.py "$OB_MU_DIST"
    OB_UC_EL2=timer OB_TIMER_PARK=1 python3 -B tests/test_hv_dist.py "$OB_MU_DIST" "$tree" \
        "${OB_MU_UART:?OB_MU_DIST exige le FD UART}" "$out"
fi
if [ -n "${OB_MU_SYNC42:-}" ]; then
    python3 -B tests/test_gic42.py "$tree" "$out"
    OB_UC_EL2=timer python3 -B tests/test_window_auto.py "$OB_MU_SYNC42"
    OB_UC_EL2=timer OB_TIMER_PARK=1 python3 -B tests/test_hv_high.py "$OB_MU_SYNC42" "$tree" \
        "${OB_MU_UART:?OB_MU_SYNC42 exige le FD UART}" "$out"
fi
if [ -n "${OB_MU_IPI:-}" ]; then
    OB_UC_EL2=timer OB_UC_IPI=1 python3 -B tests/test_window_ipi.py "$OB_MU_IPI"
    OB_UC_EL2=timer OB_UC_IPI=1 OB_TIMER_PARK=1 python3 -B tests/test_hv_icc.py "$OB_MU_IPI" \
        "$tree" "${OB_MU_UART:?OB_MU_IPI exige le FD UART}" "$out"
fi
if [ -n "${OB_MU_SGI:-}" ]; then
    for test in tests/test_hv_gicv3.py tests/test_hv_sgi.py; do
        OB_UC_EL2=timer OB_UC_IPI=sgi OB_TIMER_PARK=1 python3 -B "$test" "$OB_MU_SGI" \
            "$tree" "${OB_MU_UART:?OB_MU_SGI exige le FD UART}" "$out"
    done
fi
if [ -n "${OB_MU_WINPE:-}" ]; then
    OB_UC_EL2=timer OB_UC_IPI=multi OB_TIMER_PARK=1 python3 -B tests/test_mu_efi.py \
        "$OB_MU_WINPE" "${OB_MU_MULTI:?profil multi requis}" "$tree" "${OB_MU_FD42:?FD natif requis}" "$out"
fi
if [ -n "${OB_MU_MULTI:-}" ]; then
    OB_UC_EL2=timer OB_UC_IPI=multi OB_TIMER_PARK=1 python3 -B tests/test_psci_gic.py \
        "${OB_MULTI_SECONDS:-12}" "$OB_MU_MULTI" "$tree" "${OB_MU_UART:?OB_MU_MULTI exige le FD UART}" "$out"
fi
if [ -n "${OB_MU_PSCI_TIMER:-}" ]; then
    OB_UC_EL2=timer python3 -B tests/test_psci_timer.py "${OB_LOAD_SECONDS:-5}" \
        "$OB_MU_PSCI_TIMER" "$tree" "${OB_MU_UART:?OB_MU_PSCI_TIMER exige le FD UART}" "$out"
fi
if [ -n "${OB_MU_TIMER_WATCH:-}" ]; then
    for mode in loss stall withhold; do
        OB_UC_EL2=timer python3 -B tests/test_timer_watch.py "$mode" "${OB_WATCH_CPU:-11}" \
            "${OB_WATCH_SECONDS:-10}" "$OB_MU_TIMER_WATCH" "$tree" \
            "${OB_MU_UART:?OB_MU_TIMER_WATCH exige le FD UART}" "$out"
    done
fi
if [ -n "${OB_MU_TIMER_MULTI:-}" ]; then
    for mode in stall late withhold; do
        OB_UC_EL2=timer python3 -B tests/test_timer_watch.py "$mode" "${OB_WATCH_CPUS:-2,5,11}" \
            "${OB_MULTI_SECONDS:-15}" "$OB_MU_TIMER_MULTI" "$tree" \
            "${OB_MU_UART:?OB_MU_TIMER_MULTI exige le FD UART}" "$out"
    done
fi
if [ -n "${OB_MU_WATCH_STALL:-}" ]; then
    run_watch_case() {
        probe=$1
        shift
        OB_UC_EL2=timer python3 -u -B "tests/test_$probe.py" "$@" \
            "$OB_MU_WATCH_STALL" "$tree" "${OB_MU_UART:?OB_MU_WATCH_STALL exige le FD UART}" "$out"
    }
    OB_UC_EL2=timer python3 -B tests/test_watch_deadline.py
    run_watch_case timer_watch sequence 11,2,5 18
    run_watch_case timer_watch freeze 5 11
    run_watch_case timer_watch thaw 11 13
    run_watch_case timer_watch overlap 11,2,5 16
    for mode in brief resume absent; do
        run_watch_case primary_watch "$mode" 12
    done
fi
if [ -n "${OB_MU_FAILOVER:-}" ]; then
    run_failover_case() {
        probe=$1
        shift
        OB_UC_EL2=timer OB_TIMER_PARK=1 python3 -u -B "tests/test_$probe.py" "$@" \
            "$OB_MU_FAILOVER" "$tree" "${OB_MU_UART:?OB_MU_FAILOVER exige le FD UART}" "$out"
    }
    run_failover_case timer_watch thaw 11 13
    run_failover_case timer_watch overlap 11,2,5 16
    for mode in normal frozen late; do
        run_failover_case shell_failover "$mode"
    done
fi
if [ -n "${OB_MU_COMMAND:-}" ]; then
    for mode in normal single dual late timer arbiter triple before after stack lost loststack revoked race committed; do
        OB_UC_EL2=timer OB_TIMER_PARK=1 python3 -u -B tests/test_command_recovery.py "$mode" \
            "$OB_MU_COMMAND" "$tree" "${OB_MU_UART:?OB_MU_COMMAND exige le FD UART}" "$out"
    done
fi
