#!/usr/bin/env bash
# Run the selected setup in a fresh copy of this checkout. No stand-ins and no model.
# It uses its own register, port and Claude settings, so the live setup stays untouched.
set -euo pipefail
umask 077
case "${1:-}" in
    codex|claude) harness=$1 ;;
    *) echo "Pass codex or claude explicitly." >&2; exit 2 ;;
esac
source="$(git rev-parse --show-toplevel)"
mkdir -p "$HOME/.asexec/tests"
out=$(mktemp -d "$HOME/.asexec/tests/SETUP-XXXXXXXX")
repo="$out/checkout"
echo "Private test directory $out"
free_port() { python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }
unset UV_PROJECT_ENVIRONMENT PYTHONPATH VIRTUAL_ENV
export ASEXEC_HOME="$out/home" ASEXEC_PORT CLAUDE_CONFIG_DIR="$out/claude-settings"
ASEXEC_PORT=$(free_port)
blocker=
launch() { bash "$repo/scripts/claude.sh" "$@"; }
finish() {
    local code=$?
    [[ -z "$blocker" ]] || kill "$blocker" 2>/dev/null || true
    if [[ "$harness" == claude ]]; then launch stop >/dev/null 2>&1 || true; fi
    [[ $code == 0 ]] && echo 'PASS setup' || echo "FAIL setup. See $out" >&2
}
trap finish EXIT
die() { echo "FAIL $1" >&2; exit 1; }
ok() { echo "PASS $1"; }
says() { # TEXT COMMAND...: require the output to contain TEXT
    local text="$1" output
    shift
    output=$("$@" 2>&1) || true
    [[ "$output" == *"$text"* ]] || die "Expected '$text' from '$*', got: $output"
}
url() { echo "http://127.0.0.1:$ASEXEC_PORT"; }
login() { # CODE_FILE: print the HTTP status of a dashboard sign-in
    tr -d '\n' <"$1" | curl -s -o /dev/null -w '%{http_code}' -H "Origin: $(url)" \
        --data-urlencode token@- "$(url)/login"
}
mcp() { # CODE_FILE: print the HTTP status of an MCP request
    printf 'header = "Authorization: Bearer %s"\n' "$(<"$1")" |
        curl -s -o /dev/null -w '%{http_code}' -K - -H 'Content-Type: application/json' \
            -H 'Accept: application/json, text/event-stream' \
            -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' "$(url)/mcp"
}

mkdir "$repo" "$CLAUDE_CONFIG_DIR"
# Copy tracked and new files as they are now, as a fresh clone of this version would have them.
git -C "$source" ls-files -z --cached --others --exclude-standard |
    (cd "$source" && xargs -0 tar cf - ) | tar xf - -C "$repo"
git -C "$repo" init -q
commit() { git -C "$repo" -c user.name=test -c user.email=test@example.com commit -q --allow-empty -m "$1"; }
git -C "$repo" add -A
commit one
cd "$repo"

if [[ "$harness" == codex ]]; then
    python3 tests/google_docs_demo/team_sync/practice_gateway.py "$out"
    exit
fi

launch setup
launch status
[[ $(login "$ASEXEC_HOME/browser.code") == 303 ]] || die 'The sign-in code was refused'
[[ $(mcp "$ASEXEC_HOME/agent.code") == 200 ]] || die 'The MCP code was refused'
echo wrong >"$out/wrong.code"
[[ $(login "$out/wrong.code") != 303 && $(mcp "$out/wrong.code") == 401 ]] || die 'A wrong code worked'
ok 'Fresh setup, dashboard sign-in and MCP'

says "$(url)/mcp" claude mcp get asexec
before=$(cat "$ASEXEC_HOME/register/storage.json" "$ASEXEC_HOME/browser.code" | shasum)
launch setup >/dev/null
[[ "$before" == "$(cat "$ASEXEC_HOME/register/storage.json" "$ASEXEC_HOME/browser.code" | shasum)" ]] ||
    die 'Running setup again changed the register or codes'
ok 'Running setup again is harmless'

commit two
says 'older code' launch status
launch restart
output=$(launch status)
[[ "$output" != *'older code'* ]] || die 'Restart did not load the new code'
ok 'Status warns after an update and restart clears it'

cp "$ASEXEC_HOME/browser.code" "$out/old.code"
cp "$out/wrong.code" "$ASEXEC_HOME/browser.code"
! launch status >/dev/null 2>&1 || die 'Status accepted a bad code'
says 'claude.sh renew' launch status
says 'claude.sh renew' launch code
launch renew
launch status
! cmp -s "$out/old.code" "$ASEXEC_HOME/browser.code" || die 'Renew kept the old code'
[[ $(login "$ASEXEC_HOME/browser.code") == 303 && $(mcp "$ASEXEC_HOME/agent.code") == 200 ]] ||
    die 'The renewed codes do not work'
ok 'Invalid browser code is reported and renewed'

launch checkpoint >/dev/null
launch verify "$ASEXEC_HOME/checkpoint.json"
python3 - "$ASEXEC_HOME/checkpoint.json" "$out/damaged.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
key = max((k for k in data if isinstance(data[k], str)), key=lambda k: len(data[k]))
data[key] = data[key][:-9] + ("A" if data[key][-9] != "A" else "B") + data[key][-8:]
json.dump(data, open(sys.argv[2], "w"))
PY
! launch verify "$out/damaged.json" >/dev/null 2>&1 || die 'A damaged backup passed'
ok 'Backup verified and a damaged backup refused'

kill -9 "$(<"$ASEXEC_HOME/server.pid")"
sleep 1
says 'Not running' launch status
launch start
launch status
launch stop
! curl -s -o /dev/null "$(url)/" || die 'Stop left the gateway running'
ok 'Recovers after a crash and stops cleanly'

ASEXEC_PORT=$(free_port)
python3 -m http.server --bind 127.0.0.1 "$ASEXEC_PORT" >/dev/null 2>&1 &
blocker=$!
for _ in $(seq 40); do ! curl -s -o /dev/null "$(url)/" || break; sleep 0.25; done
says 'used by another program' launch start
kill "$blocker"
wait "$blocker" 2>/dev/null || true
blocker=
launch setup >/dev/null
says "$(url)/mcp" claude mcp get asexec
[[ $(mcp "$ASEXEC_HOME/agent.code") == 200 ]] || die 'The moved gateway refused MCP'
ok 'Busy port reported, and a new port updates the MCP connection'
