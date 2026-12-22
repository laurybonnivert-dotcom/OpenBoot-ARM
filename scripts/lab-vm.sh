#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
export LIMA_HOME="$PWD/cache/vm" LIMA_CACHE_HOME="$PWD/cache/lima-images"
mkdir -p "$LIMA_HOME" "$LIMA_CACHE_HOME"
ctl=cache/lima-dist/bin/limactl
if [ "$1" = create ]; then
    exec "$ctl" create --name=mu --tty=false --vm-type=vz --cpus=4 --memory=5 --disk=24 --plain --mount-none --containerd=none template:ubuntu-24.04
fi
exec "$ctl" "$@"
