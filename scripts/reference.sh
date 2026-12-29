#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
super=c507c8d00f6617a47814d6ce76a798342e3279f7
pin=57541fa9930776f68beefdf5470b7ac2a25faf73
test "$(git -C upstream/windows-on-m1 rev-parse "$super:m1n1_windows")" = "$pin"
out=$(mktemp -d build/ref.XXXXXX)
echo "$out"
mkdir "$out/m1n1_windows"
git -C upstream/windows-on-m1 archive "$super" drivers/apple-agx/shared > "$out/headers.tar"
tar xf "$out/headers.tar" -C "$out"
git -C upstream/paulsmir/m1n1_windows archive "$pin" > "$out/source.tar"
tar xf "$out/source.tar" -C "$out/m1n1_windows"
tag=$pin
profile=${1:-}
requested=$profile
variant=$profile
if [ "$variant" = t6040-halt ]; then variant=t6040-active; fi
if [ "$variant" = t6040-pending ] || [ "$variant" = t6040-active ]; then profile=t6040-smp; fi
if [ "$profile" = t6040-lab ] || [ "$profile" = t6040-stop ] || [ "$profile" = t6040-smp ]; then
    shift
    git apply --directory="$out/m1n1_windows" port/t6040.patch
    set -- RELEASE=1 EXTRA_CFLAGS=-DTARGET=T6040 "$@"
    tag="$pin-openboot-$requested"
    if [ "$profile" = t6040-stop ] || [ "$profile" = t6040-smp ]; then
        git apply --directory="$out/m1n1_windows" port/el2_stop.patch
        git apply --directory="$out/m1n1_windows" port/start.patch
        git apply --directory="$out/m1n1_windows" port/psci.patch
        cp port/psci_t6040.h port/start_adt.h port/topology.h port/topology.c "$out/m1n1_windows/src/"
        cp port/el2_stop.h port/el2_restore.h port/el2_slot.h port/el2_retry.c "$out/m1n1_windows/src/"
        if [ "$profile" = t6040-smp ]; then
            git apply --directory="$out/m1n1_windows" port/smp_recovery.patch
            cp port/smp_gate.h port/smp_start.h port/smp_send.h "$out/m1n1_windows/src/"
            if [ "$variant" = t6040-pending ] || [ "$variant" = t6040-active ]; then
                git apply --directory="$out/m1n1_windows" port/smp_pending.patch
                cp port/smp_pending.h "$out/m1n1_windows/src/"
                if [ "$variant" = t6040-active ]; then
                    git apply --directory="$out/m1n1_windows" port/smp_active.patch
                    cp port/smp_active.h "$out/m1n1_windows/src/"
                    if [ "$requested" = t6040-halt ]; then
                        git apply --directory="$out/m1n1_windows" port/smp_halt.patch
                        cp port/smp_halt.h "$out/m1n1_windows/src/"
                    fi
                fi
            fi
        fi
    fi
fi
if [ "${OB_RENDEZVOUS:-0}" = 1 ]; then
    test "$variant" = t6040-active || { echo "OB_RENDEZVOUS exige la base t6040-active" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/rendezvous.patch
    tag="$tag-rendezvous"
fi
if [ "${OB_RV_QUARANTINE:-0}" = 1 ]; then
    if [ "$requested" != t6040-halt ] || [ "${OB_RENDEZVOUS:-0}" != 1 ]; then
        echo "OB_RV_QUARANTINE exige t6040-halt et OB_RENDEZVOUS=1" >&2
        exit 2
    fi
    git apply --directory="$out/m1n1_windows" port/rendezvous_quarantine.patch
    tag="$tag-quarantine"
fi
if [ "${OB_PSCI_PARALLEL:-0}" = 1 ]; then
    test "${OB_RV_QUARANTINE:-0}" = 1 || { echo "OB_PSCI_PARALLEL exige OB_RV_QUARANTINE=1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/psci_parallel.patch
    tag="$tag-parallel"
fi
if [ "${OB_PSCI_INFLIGHT:-0}" = 1 ]; then
    test "${OB_PSCI_PARALLEL:-0}" = 1 || { echo "OB_PSCI_INFLIGHT exige OB_PSCI_PARALLEL=1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/psci_inflight.patch
    tag="$tag-inflight"
fi
if [ "${OB_RV_MIXED:-0}" = 1 ]; then
    test "${OB_PSCI_INFLIGHT:-0}" = 1 || { echo "OB_RV_MIXED exige OB_PSCI_INFLIGHT=1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/rv_mixed.patch
    tag="$tag-mixed"
fi
if [ "${OB_AIC_RELAY:-0}" = 1 ]; then
    test "${OB_RV_MIXED:-0}" = 1 || { echo "OB_AIC_RELAY exige OB_RV_MIXED=1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/relay_vgic.patch
    cp port/irouter.[ch] port/aic_relay.[ch] port/relay_vgic.[ch] "$out/m1n1_windows/src/"
    tag="$tag-relay"
fi
if [ "${OB_HV_IRQ:-0}" = 1 ]; then
    test "${OB_AIC_RELAY:-0}" = 1 || { echo "OB_HV_IRQ exige OB_AIC_RELAY=1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/lab_gicc.patch
    cp port/lab_gicc.c "$out/m1n1_windows/src/"
    tag="$tag-gicc"
fi
if [ "${OB_HV_TIMER:-0}" = 1 ]; then
    test "${OB_HV_IRQ:-0}" = 1 || { echo "OB_HV_TIMER exige OB_HV_IRQ=1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/lab_timer.patch
    cp port/lab_timer.h "$out/m1n1_windows/src/"
    tag="$tag-timer"
fi
if [ "${OB_TIMER_PARK:-0}" = 1 ]; then
    test "${OB_HV_TIMER:-0}" = 1 || { echo "OB_TIMER_PARK exige OB_HV_TIMER=1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/timer_park.patch
    tag="$tag-park"
fi
if [ "${OB_HV_DIST:-0}" = 1 ]; then
    test "${OB_TIMER_PARK:-0}" = 1 || { echo "OB_HV_DIST exige OB_TIMER_PARK=1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/lab_dist.patch
    cp port/lab_dist.h port/lab_coherence.h "$out/m1n1_windows/src/"
    tag="$tag-dist"
fi
if [ "${OB_HV_SYNC42:-0}" = 1 ]; then
    test "${OB_HV_DIST:-0}" = 1 || { echo "OB_HV_SYNC42 exige OB_HV_DIST=1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/lab_sync42.patch
    cp port/lab_sync.h port/lab_typer.h "$out/m1n1_windows/src/"
    tag="$tag-sync42"
fi
if [ "${OB_HV_IPI:-0}" = 1 ]; then
    test "${OB_HV_SYNC42:-0}" = 1 || { echo "OB_HV_IPI exige OB_HV_SYNC42=1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/lab_ipi.patch
    cp port/lab_icc.h "$out/m1n1_windows/src/"
    tag="$tag-ipi"
fi
if [ "${OB_HV_SGI:-0}" = 1 ]; then
    test "${OB_HV_IPI:-0}" = 1 || { echo "OB_HV_SGI exige OB_HV_IPI=1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/lab_sgi.patch
    cp port/lab_gicr.h port/lab_sgi.h "$out/m1n1_windows/src/"
    tag="$tag-sgi"
fi
if [ "${OB_HV_XHCI:-0}" = 1 ]; then
    if [ "${OB_HV_SGI:-0}" != 1 ] ||
       { [ "${OB_HV_SMP_GIC:-0}" = 1 ] && [ "${OB_HV_WINPE:-0}" != 1 ]; }; then
        echo "OB_HV_XHCI exige le profil SGI ou WinPE" >&2
        exit 2
    fi
    git apply --directory="$out/m1n1_windows" port/lab_xhci.patch
    tag="$tag-xhci"
fi
if [ "${OB_HV_SMP_GIC:-0}" = 1 ]; then
    test "${OB_HV_SGI:-0}" = 1 || { echo "OB_HV_SMP_GIC exige OB_HV_SGI=1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/lab_multi.patch
    tag="$tag-multi"
fi
if [ "${OB_HV_WINPE:-0}" = 1 ]; then
    test "${OB_HV_SMP_GIC:-0}" = 1 || { echo "OB_HV_WINPE exige OB_HV_SMP_GIC=1" >&2; exit 2; }
    cp port/lab_winpe.h "$out/m1n1_windows/src/"
    git apply --directory="$out/m1n1_windows" port/lab_winpe.patch
    tag="$tag-winpe"
fi
if [ "${OB_HV_WINPE_PAIR:-0}" = 1 ]; then
    test "${OB_HV_WINPE:-0}:${OB_HV_XHCI:-0}" = 1:1 || { echo "Le profil à deux CPU exige WinPE et XHC1" >&2; exit 2; }
    git apply --directory="$out/m1n1_windows" port/lab_pair.patch
    tag="$tag-pair"
fi
fat=$(git -C upstream/paulsmir/m1n1_windows rev-parse "$pin:rust/vendor/rust-fatfs")
git -C upstream/rafalh/rust-fatfs archive "$fat" > "$out/fat.tar"
tar xf "$out/fat.tar" -C "$out/m1n1_windows/rust/vendor/rust-fatfs"
tools="$PWD/cache/toolchain"
llvm="$tools/lib/rustlib/aarch64-apple-darwin/bin"
dist="$PWD/cache/dist"
cd "$out/m1n1_windows"
export CARGO_NET_OFFLINE=true M1N1_VERSION_TAG="$tag"
mkdir -p crates .cargo
while read -r hash file; do
    echo "$hash  $dist/$file" | shasum -a 256 -c -
    tar xf "$dist/$file" -C crates
    printf '{"files":{},"package":"%s"}\n' "$hash" > "crates/${file%.crate}/.cargo-checksum.json"
done < "$dist/crates.sha256"
cat > .cargo/config.toml <<'CONFIG'
[source.crates-io]
replace-with = "local"
[source.local]
directory = "crates"
CONFIG
export PATH="../../../cache/toolchain/bin:$PATH" RUSTC="$tools/bin/rustc"
aliasdir=$(mktemp -d /tmp/openboot.XXXXXX)
trap 'unlink "$aliasdir/work"; rmdir "$aliasdir"' EXIT
ln -s "$PWD" "$aliasdir/work"
export RUSTC="$aliasdir/work/../../../cache/toolchain/bin/rustc"
RUSTC_BOOTSTRAP=rust cargo build --frozen --target aarch64-unknown-none-softfloat --lib --release --manifest-path rust/Cargo.toml --target-dir "$aliasdir/work/build"
cp build/aarch64-unknown-none-softfloat/release/librust.a build/librust.a
make -j4 TOOLCHAIN=/usr/bin/ LLDDIR=/usr/bin/ ARCH=aarch64-linux-gnu LD="$llvm/rust-lld -flavor gnu" OBJCOPY="$llvm/llvm-objcopy" CARGO_FLAGS=--frozen "$@"
