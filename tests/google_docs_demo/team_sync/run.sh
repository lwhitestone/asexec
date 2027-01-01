#!/usr/bin/env bash
# Run in a dedicated environment so the checkout's .venv and the live gateway stay untouched.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here/../../.."
case "${1:-}" in
  MCP|UI) script=replay.py ;;
  IMPORT) script=import_check.py ;;
  *) echo "Usage: bash $0 MCP|UI [--short] [--headed] [--out NEW_PATH] [--handoffs] | IMPORT [--doc LINK] [--out NEW_PATH]" >&2; exit 2 ;;
esac
command -v uv >/dev/null || { echo "Install uv first." >&2; exit 1; }
unset PYTHONPATH VIRTUAL_ENV
export UV_PROJECT_ENVIRONMENT="$HOME/.asexec/test-env/$(git rev-parse --short HEAD)"
run=(uv run --locked --extra team --with playwright==1.60.0)
if [[ " $* " == *" --headed "* ]]; then
  "${run[@]}" python -m playwright install chromium
else
  "${run[@]}" python -m playwright install chromium --only-shell
fi
[ "$1" != IMPORT ] || { shift; export PYTHONPATH="$PWD"; }
exec "${run[@]}" python -u "$here/$script" "$@"
