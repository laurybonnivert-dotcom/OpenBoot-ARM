#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
export GIT_TERMINAL_PROMPT=0
for pair in paulsmir/windows-on-m1 paulsmir/m1n1_windows paulsmir/apple_silicon_platforms_mu NT-for-ASi/m1n1_windows NT-for-ASi/apple_silicon_platforms_mu NT-for-ASi/apple_silicon_nt_drivers AsahiLinux/m1n1 ZonatedCord/WatariBoot; do
    dest=upstream/$pair
    if [ "$pair" = paulsmir/windows-on-m1 ]; then dest=upstream/windows-on-m1; fi
    url="https://github.com/$pair.git"
    if [ ! -e "$dest" ]; then
        git clone --no-checkout --no-recurse-submodules "$url" "$dest"
    fi
    test -d "$dest/.git"
    test "$(git -C "$dest" remote get-url origin)" = "$url"
    git -C "$dest" log -1 --format="$pair %H"
    if [ "$dest" = upstream/windows-on-m1 ]; then python3 -B audit/check_windows.py; fi
done
python3 -B scripts/compare_m1n1.py upstream/AsahiLinux/m1n1 upstream/NT-for-ASi/m1n1_windows upstream/paulsmir/m1n1_windows > build/m1n1.json
for repo in upstream/*/apple_silicon_platforms_mu; do
    git -C "$repo" ls-tree -r --name-only HEAD | grep -iE 'FamilyPkg/.*\.dec$|T604' || true
done
for branch in aic_hal_ext ans_driver; do
    git -C upstream/NT-for-ASi/apple_silicon_nt_drivers ls-tree -r --name-only "origin/$branch"
done
