#!/usr/bin/env bash
#
# dev-setup.sh — one-time local dev environment setup.
#
# Usage:
#   scripts/dev-setup.sh
#
# Audit the locked dependencies before installing them with pinned tools.
#
# Run this once per clone (or after pulling dependency changes). It does
# NOT run lint or tests — use scripts/check.sh for that.

# Termux/Android has no prebuilt wheels, so uv builds these from source.
# - PyNaCl: bundled libsodium doesn't compile; use Termux's package.
# - Ruff: fat LTO runs out of memory; disable it.
if [ -n "${TERMUX_VERSION:-}" ]; then
  export SODIUM_INSTALL=system
  export CARGO_PROFILE_RELEASE_LTO=off
fi

set -euo pipefail

cd "$(dirname "$0")/.."
readonly uv_version=0.13.7
# Keep this local to setup so CI can still test other supported Python versions.
export UV_PYTHON=3.12.16

if ! command -v uv >/dev/null 2>&1; then
    echo "Installing uv $uv_version..."
    curl -LsSf "https://astral.sh/uv/$uv_version/install.sh" | sh

    # The installer places uv in ~/.local/bin (or ~/.cargo/bin on older
    # versions); that dir may not be on PATH yet in this shell.
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

    if ! command -v uv >/dev/null 2>&1; then
        echo "Error: uv installed but not found on PATH."
        echo "Open a new terminal (or 'source ~/.bashrc') and re-run this script."
        exit 1
    fi

    echo "uv installed: $(uv --version)"
fi

actual_uv=$(uv --version)
if [[ "$actual_uv" != "uv $uv_version" && "$actual_uv" != "uv $uv_version "* ]]; then
    echo "Expected uv $uv_version, found $actual_uv. Put uv $uv_version on PATH and retry." >&2
    exit 1
fi

echo "Auditing locked dependencies..."
uv audit --locked

echo "Syncing dependencies (including dev + extras)..."
uv sync --locked --all-extras --dev

echo
echo "Dev environment ready. Common commands:"
echo "  scripts/check.sh           # lint + tests"
echo "  uv run pytest              # run tests"
echo "  uv run ruff check .        # lint"
echo "  uv run ruff format .       # format"
echo "  uv run asexec --help       # run the CLI"
echo "  scripts/release.sh X.Y.Z   # cut a release"
