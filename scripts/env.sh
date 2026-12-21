# Source from repository root only. The volume name contains a colon.
export TMPDIR="$PWD/cache/tmp" XDG_CACHE_HOME="$PWD/cache" CLANG_MODULE_CACHE_PATH="$PWD/cache/modules"
export CARGO_HOME="$PWD/cache/cargo" RUSTUP_HOME="$PWD/cache/rustup" PIP_CACHE_DIR="$PWD/cache/pip" HOMEBREW_CACHE="$PWD/cache/brew"
export PYTHONDONTWRITEBYTECODE=1
mkdir -p "$TMPDIR" build upstream
