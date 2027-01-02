#!/usr/bin/env bash
# Run in a dedicated environment so the checkout's .venv and the live gateway stay untouched.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here/../../.."
usage() {
  echo "Usage: bash $0 MCP|UI [--short] [--headed] [--out PATH] [--handoffs --harness codex|claude] | SETUP|PRACTICE|IMPORT --harness codex|claude [IMPORT options] | DEMO --harness claude" >&2
  exit 2
}
case "${1:-}" in
  SETUP|PRACTICE|IMPORT|DEMO) need_harness=yes ;;
  MCP|UI) need_harness=no ;;
  *) usage ;;
esac
harness=
expect_value=no
for arg in "$@"; do
  if [[ "$expect_value" == yes ]]; then
    case "$arg" in
      codex|claude) harness="$arg" ;;
      *) usage ;;
    esac
    expect_value=no
    continue
  fi
  case "$arg" in
    --handoffs) need_harness=yes ;;
    --harness) [[ -z "$harness" ]] || usage; expect_value=yes ;;
    --harness=*) usage ;;
  esac
done
[[ "$expect_value" == no ]] || usage
if [[ "$need_harness" == yes ]]; then
  [[ -n "$harness" ]] || { echo "Specify --harness codex or --harness claude. No default." >&2; usage; }
  command -v "$harness" >/dev/null || { echo "Install $harness first." >&2; exit 1; }
  export ASEXEC_REVIEWER="$harness"
  echo "Selected harness: $harness"
elif [[ -n "$harness" ]]; then
  usage
fi
case "$1" in
  SETUP|PRACTICE)
    [[ $# == 3 ]] || usage
    if [[ "$1" == PRACTICE ]]; then exec bash "$here/practice_check.sh" "$harness"; fi
    exec bash "$here/setup_check.sh" "$harness" ;;
  MCP|UI) script=replay.py ;;
  IMPORT) script=import_check.py ;;
  DEMO) script=demo_check.py ;;
esac
command -v uv >/dev/null || { echo "Install uv first." >&2; exit 1; }
unset PYTHONPATH VIRTUAL_ENV
export UV_PROJECT_ENVIRONMENT="$HOME/.asexec/test-env/$(git rev-parse --short HEAD)-$(printf %s "$PWD" | shasum | cut -c1-12)"
run=(uv run --locked --extra team --with playwright==1.60.0)
if [[ " $* " == *" --headed "* ]]; then
  "${run[@]}" python -m playwright install chromium
else
  "${run[@]}" python -m playwright install chromium --only-shell
fi
[[ "$1" != IMPORT && "$1" != DEMO ]] || { shift; export PYTHONPATH="$PWD:$here"; }
exec "${run[@]}" python -u "$here/$script" "$@"
