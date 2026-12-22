#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
export GIT_TERMINAL_PROMPT=0
mu=upstream/paulsmir/apple_silicon_platforms_mu
rev=4ffc47444fce1f6bdc31f5082278b5d023a537ef
test "$(git -C upstream/windows-on-m1 rev-parse c507c8d00f6617a47814d6ce76a798342e3279f7:mu)" = "$rev"
case "${1:-pinned}" in
    pinned) ;;
    pre-ans) rev=4ce521db34e2af49f22d3a2dd0e0004a40fad680 ;;
    *) exit 2 ;;
esac
echo "Mu $rev"
mkdir -p upstream/mu-deps
failed=0
for item in Common/MU Common/MU_OEM_SAMPLE Common/TIANO MU_BASECORE Common/MU_DFCI Silicon/ARM/TIANO mu_feature_debugger; do
    sha=$(git -C "$mu" rev-parse "$rev:$item")
    url=$(git -C "$mu" config --blob "$rev:.gitmodules" --get "submodule.$item.url")
    case "$url" in
      https://github.com/paulsmir/apple_silicon_platforms_mu.git) repo=$mu ;;
      https://github.com/Microsoft/mu_silicon_arm_tiano.git|https://github.com/microsoft/mu_feature_dfci.git|https://github.com/microsoft/mu_feature_debugger.git) repo=upstream/mu-deps/${url##*/} ;;
      *) exit 2 ;;
    esac
    if ! git -C "$repo" cat-file -e "$sha^{commit}" 2>/dev/null; then
        repo=upstream/mu-deps/${url##*/}
        if [ ! -e "$repo" ]; then git init -q --bare "$repo"; fi
        if ! git -C "$repo" cat-file -e "$sha^{commit}" 2>/dev/null; then
            git -C "$repo" fetch --no-tags --depth=1 "$url" "$sha:refs/heads/pin-$sha" || { failed=1; continue; }
        fi
    fi
    git -C "$repo" cat-file -e "$sha^{commit}"
    echo "$item $sha $repo"
    git -C "$repo" ls-tree -r "$sha" | awk '$1=="160000" {print "  nested", $3,$4}'
done
exit "$failed"
