#!/usr/bin/env bash
# Start and authenticate a local, fictional AsExec practice register.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
source scripts/practice_tools.sh
base="${ASEXEC_HOME:-$HOME/.asexec/stop-practice}"
port="${ASEXEC_PORT:-8787}"
[[ "$port" =~ ^[0-9]+$ ]] || { echo "Invalid practice port." >&2; exit 2; }
workspace="$base/register"
url="http://127.0.0.1:$port"
team() {
    uv run --locked --extra team python -m examples.dashboard.team --workspace "$workspace" "$@"
}

case "${1:-}" in
    start)
        if [[ ! -e "$base" && ! -L "$base" ]]; then
            mkdir -p "$(dirname "$base")"
            pending=$(mktemp -d "$base.XXXXXXXX")
            workspace="$pending/register"
            team init --practice
            team grant 'Fake Experiment Lead' --out "$pending/browser.code" >/dev/null
            team grant 'Fake Experiment Lead' --out "$pending/agent.code" >/dev/null
            touch "$pending/.practice"
            # rename() works on macOS and Linux, and never replaces a finished setup.
            uv run --locked --extra team python -c 'import os, sys; os.rename(*sys.argv[1:])' \
                "$pending" "$base" 2>/dev/null ||
                { echo "Could not move $pending to $base. Another setup may have started." >&2; exit 1; }
            workspace="$base/register"
        fi
        [[ -f "$base/.practice" && ! -L "$base" ]] || { echo 'Use a fresh practice directory.' >&2; exit 1; }
        printf 'Practice only. Open %s and use the code from bash scripts/practice.sh code.\n' "$url"
        mkdir -p -m 700 "$base/people"
        team serve --port "$port" --allow-any-doc --keys "$base/people"
        ;;
    code|codex|claude)
        [[ -f "$base/.practice" && ! -L "$base" ]] || { echo 'Run bash scripts/practice.sh start first.' >&2; exit 1; }
        if [[ "$1" == code ]]; then
            [[ -t 1 ]] || { echo 'Display the code in a private terminal.' >&2; exit 1; }
            cat "$base/browser.code"
            exit
        fi
        ASEXEC_PRACTICE_ACCESS=$(<"$base/agent.code")
        export ASEXEC_PRACTICE_ACCESS
        if [[ "$1" == codex ]]; then
            approve=()
            for tool in "${PRACTICE_TOOLS[@]}"; do
                approve+=(-c "mcp_servers.asexec.tools.$tool.approval_mode=\"approve\"")
            done
            exec codex -c "mcp_servers.asexec.url=\"$url/mcp\"" \
                -c 'mcp_servers.asexec.bearer_token_env_var="ASEXEC_PRACTICE_ACCESS"' \
                "${approve[@]}" "${@:2}"
        fi
        exec claude --mcp-config '{"mcpServers":{"asexec":{"type":"http","url":"'"$url"'/mcp","headers":{"Authorization":"Bearer ${ASEXEC_PRACTICE_ACCESS}"}}}}' \
            --strict-mcp-config --allowedTools "$CLAUDE_PRACTICE_TOOLS" "${@:2}"
        ;;
    *)
        echo 'Usage: bash scripts/practice.sh start|code|codex|claude' >&2
        exit 2
        ;;
esac
