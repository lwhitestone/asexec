#!/usr/bin/env bash
# Set up and run AsExec for Claude Code: register, dashboard and MCP connection.
set -euo pipefail
umask 077
repo="$(cd "$(dirname "$0")/.." && pwd)"
cd "$repo"
base="${ASEXEC_HOME:-$HOME/.asexec/claude}"
port="${ASEXEC_PORT:-8788}"
key="$HOME/.asexec/host/anthropic.token"
workspace="$base/register"
url="http://127.0.0.1:$port"
team() {
    uv run --locked --extra team python -m examples.dashboard.team --workspace "$workspace" "$@"
}
fail() { echo "$1" >&2; exit 1; }
running() {
    [[ -f "$base/server.pid" ]] || return 1
    # A saved PID can be reused by another program, so check what it is.
    ps -p "$(<"$base/server.pid")" -o command= 2>/dev/null | grep -qF -- "--workspace $workspace"
}

case "${1:-}" in
    setup)
        command -v uv >/dev/null || fail 'Install uv first.'
        command -v claude >/dev/null || fail 'Install Claude Code first.'
        if [[ ! -e "$base" ]]; then
            options=(--practice)
            [[ "${2:-}" != --team ]] || options=()
            # With a saved API key the register lives in Anthropic memory. Without one, the
            # Claude subscription keeps encrypted checkpoints of a local register.
            [[ ! -f "$key" ]] || options+=(--access "$key")
            mkdir -p "$(dirname "$base")"
            pending=$(mktemp -d "$base.XXXXXXXX")
            workspace="$pending/register"
            team init --provider anthropic ${options[@]+"${options[@]}"}
            name='Fake Experiment Lead'
            [[ "${2:-}" != --team ]] || name="${3:?Usage: scripts/claude.sh setup --team \"Your Name\"}"
            team grant "$name" --out "$pending/browser.code" >/dev/null
            team grant "$name" --out "$pending/agent.code" >/dev/null
            [[ ! -e "$base" ]] || fail "Another setup created $base first. Left $pending in place."
            mv "$pending" "$base"
            workspace="$base/register"
        fi
        [[ -f "$workspace/storage.json" ]] || fail "$base is not an AsExec setup."
        ASEXEC_HOME="$base" ASEXEC_PORT="$port" bash "$repo/scripts/claude.sh" start
        if ! claude mcp get asexec >/dev/null 2>&1; then
            config=$(python3 -c 'import json, shlex, sys
print(json.dumps(dict(type="http", url=sys.argv[1], headersHelper=shlex.join(sys.argv[2:]))))' \
                "$url/mcp" env "ASEXEC_HOME=$base" bash "$repo/scripts/claude.sh" headers)
            claude mcp add-json --scope local asexec "$config"
        fi
        echo "Dashboard: $url (copy the sign-in code with: bash scripts/claude.sh code)"
        echo 'Reopen Claude Code in this folder, trust it if asked, then check /mcp for asexec.'
        ;;
    start)
        [[ -f "$workspace/storage.json" ]] || fail 'Run bash scripts/claude.sh setup first.'
        if running; then echo "Already running at $url"; exit; fi
        ! curl -s -o /dev/null "$url/" || fail "Port $port is used by another program."
        # Claude drafts promises. Google Doc links are read with the signed-in Codex Drive app.
        ASEXEC_REVIEWER="${ASEXEC_REVIEWER:-claude}" nohup env -u CLAUDECODE -u CLAUDE_EFFORT \
            .venv/bin/python -m examples.dashboard.team --workspace "$workspace" \
            serve --port "$port" --allow-any-doc >"$base/server.log" 2>&1 </dev/null &
        echo $! >"$base/server.pid"
        for _ in $(seq 60); do
            running || fail "The gateway stopped. See $base/server.log"
            if curl -sf -o /dev/null "$url/"; then echo "Running at $url"; exit; fi
            sleep 0.5
        done
        fail "The gateway did not answer. See $base/server.log"
        ;;
    stop)
        running || { echo 'Not running.'; exit; }
        kill "$(<"$base/server.pid")"
        rm "$base/server.pid"
        ;;
    status)
        running && echo "Running at $url" || { echo 'Not running. Use: bash scripts/claude.sh start'; exit 1; }
        ;;
    code)
        # Never print the code: an agent may be running this command.
        command -v pbcopy >/dev/null || fail "Open $base/browser.code in a private editor."
        tr -d '\n' <"$base/browser.code" | pbcopy
        echo 'Copied the sign-in code to your clipboard.'
        ;;
    headers)
        [[ ! -t 1 ]] || fail 'Claude Code runs this to connect. It prints a secret.'
        printf '{"Authorization":"Bearer %s"}\n' "$(<"$base/agent.code")"
        ;;
    checkpoint) team checkpoint --out "$base/checkpoint.json"; echo "$base/checkpoint.json" ;;
    verify) team verify-checkpoint "${2:?Give the file read back from the Artifact}" ;;
    *)
        echo 'Usage: bash scripts/claude.sh setup [--team "Your Name"] | start | stop | status | code | checkpoint | verify FILE' >&2
        exit 2
        ;;
esac
