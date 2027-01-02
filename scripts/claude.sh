#!/usr/bin/env bash
# Set up and run AsExec for Claude Code: register, dashboard and MCP connection.
set -euo pipefail
umask 077
repo="$(cd "$(dirname "$0")/.." && pwd)"
cd "$repo"
source scripts/practice_tools.sh
base="${ASEXEC_HOME:-$HOME/.asexec/claude}"
port="${ASEXEC_PORT:-8788}"
key="$HOME/.asexec/host/anthropic.token"
workspace="$base/register"
# Your own signing keys. The dashboard signs with them here, so you never choose a file.
people="${ASEXEC_KEYS:-$(dirname "$base")/people}"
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

code_works() {
    # Send the code without its final newline, as a person pastes it.
    [[ "$(tr -d '\n' <"$base/browser.code" | curl -s -o /dev/null -w '%{http_code}' \
        -H "Origin: $url" --data-urlencode token@- "$url/login")" == 303 ]]
}
version() { git -C "$repo" rev-parse HEAD 2>/dev/null || echo unknown; }
warn_if_old() {
    [[ "$(cat "$base/server.version" 2>/dev/null)" == "$(version)" ]] ||
        echo 'The running gateway uses older code. Run: bash scripts/claude.sh restart'
}
grant_codes() { # NAME DIRECTORY
    # Codes are written to new files first, so a failure never loses the old ones.
    local new
    new=$(mktemp -d "$2/.codes.XXXXXXXX")
    team grant "$1" --out "$new/browser.code" >/dev/null
    team grant "$1" --out "$new/agent.code" >/dev/null
    printf '%s\n' "$1" >"$new/name"
    mv -f "$new/browser.code" "$new/agent.code" "$new/name" "$2/"
    rmdir "$new"
}

case "${1:-}" in
    setup)
        command -v claude >/dev/null || fail 'Install Claude Code first.'
        export ASEXEC_HOME="$base" ASEXEC_PORT="$port"
        shift
        bash "$repo/scripts/claude.sh" init "$@"
        bash "$repo/scripts/claude.sh" start
        bash "$repo/scripts/claude.sh" connect
        echo "Dashboard: $url (copy the sign-in code with: bash scripts/claude.sh code)"
        echo 'Quit Claude Code and run: bash scripts/claude.sh open. Trust the folder if asked.'
        ;;
    init)
        command -v uv >/dev/null || fail 'Install uv first.'
        if [[ ! -e "$base" ]]; then
            name='Fake Experiment Lead'
            options=(--practice)
            if [[ "${2:-}" == --team ]]; then
                name="${3:?Usage: scripts/claude.sh setup --team \"Your Name\"}"
                options=()
            fi
            # With a saved API key the register lives in Anthropic memory. Without one, the
            # Claude subscription keeps encrypted checkpoints of a local register.
            [[ ! -f "$key" ]] || options+=(--access "$key")
            mkdir -p "$(dirname "$base")"
            pending=$(mktemp -d "$base.XXXXXXXX")
            workspace="$pending/register"
            team init --provider anthropic ${options[@]+"${options[@]}"}
            grant_codes "$name" "$pending"
            [[ ! -e "$base" ]] || fail "Another setup created $base first. Left $pending in place."
            mv "$pending" "$base"
            workspace="$base/register"
        fi
        [[ -f "$workspace/storage.json" ]] || fail "$base is not an AsExec setup."
        ;;
    connect)
        if ! claude mcp get asexec 2>/dev/null | grep -qF "URL: $url/mcp"; then
            claude mcp remove --scope local asexec >/dev/null 2>&1 || true
            config=$(python3 -c 'import json, shlex, sys
print(json.dumps(dict(type="http", url=sys.argv[1], headersHelper=shlex.join(sys.argv[2:]))))' \
                "$url/mcp" env "ASEXEC_HOME=$base" bash "$repo/scripts/claude.sh" headers)
            claude mcp add-json --scope local asexec "$config"
        fi
        ;;
    start)
        [[ -f "$workspace/storage.json" ]] || fail 'Run bash scripts/claude.sh setup first.'
        if running; then echo "Already running at $url"; warn_if_old; exit; fi
        ! curl -s -o /dev/null "$url/" || fail "Port $port is used by another program."
        # Install exactly what this version of the checkout needs before starting it.
        uv sync --locked --inexact --extra team --quiet
        mkdir -p -m 700 "$people"
        # Claude drafts promises. Google Doc links are read with the signed-in Codex Drive app.
        ASEXEC_REVIEWER=claude nohup env -u CLAUDECODE -u CLAUDE_EFFORT \
            .venv/bin/python -m examples.dashboard.team --workspace "$workspace" \
            serve --port "$port" --allow-any-doc --keys "$people" >"$base/server.log" 2>&1 </dev/null &
        echo $! >"$base/server.pid"
        version >"$base/server.version"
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
        for _ in $(seq 60); do running || break; sleep 0.25; done
        ! running || fail 'The gateway is still finishing an action. Try again shortly.'
        rm "$base/server.pid"
        echo 'Stopped.'
        ;;
    restart)
        export ASEXEC_HOME="$base" ASEXEC_PORT="$port"
        bash "$repo/scripts/claude.sh" stop
        bash "$repo/scripts/claude.sh" start
        ;;
    status)
        running || { echo 'Not running. Use: bash scripts/claude.sh start'; exit 1; }
        echo "Running at $url"
        warn_if_old
        code_works || { echo 'Your codes expired. Run: bash scripts/claude.sh renew'; exit 1; }
        command -v codex >/dev/null && codex login status >/dev/null 2>&1 ||
            echo 'Google Doc links need Codex. Run codex login, or paste the plan text.'
        ;;
    code)
        # Never print the code: an agent may be running this command.
        ! running || code_works || fail 'Your code expired. Run: bash scripts/claude.sh renew'
        command -v pbcopy >/dev/null || fail "Open $base/browser.code in a private editor."
        tr -d '\n' <"$base/browser.code" | pbcopy
        echo 'Copied the sign-in code to your clipboard.'
        ;;
    renew)
        [[ -f "$workspace/storage.json" ]] || fail 'Run bash scripts/claude.sh setup first.'
        name=$(cat "$base/name" 2>/dev/null || true)
        [[ -n "$name" || ! -d "$workspace/fake-signers" ]] || name='Fake Experiment Lead'
        [[ -n "$name" ]] || fail "Write your name in $base/name, then try again."
        grant_codes "$name" "$base"
        echo 'Created new codes for 30 days. Copy yours with: bash scripts/claude.sh code'
        echo 'In Claude Code, open /mcp and reconnect asexec.'
        ;;
    open)
        # Practice people are fictional, so the agent may act for them without asking each time.
        [[ -f "$workspace/storage.json" ]] || fail 'Run bash scripts/claude.sh setup first.'
        if [[ -d "$workspace/fake-signers" ]]; then
            exec claude "${@:2}" --allowedTools "$CLAUDE_PRACTICE_TOOLS"
        fi
        exec claude "${@:2}"
        ;;
    headers)
        [[ ! -t 1 ]] || fail 'Claude Code runs this to connect. It prints a secret.'
        printf '{"Authorization":"Bearer %s"}\n' "$(<"$base/agent.code")"
        ;;
    checkpoint) team checkpoint --out "$base/checkpoint.json"; echo "$base/checkpoint.json" ;;
    verify) team verify-checkpoint "${2:?Give the file read back from the Artifact}" ;;
    *)
        echo 'Usage: bash scripts/claude.sh setup [--team "Your Name"] | open | start | stop | restart | status | code | renew | checkpoint | verify FILE' >&2
        exit 2
        ;;
esac
