#!/usr/bin/env bash
# One agent completes a whole practice run through scripts/practice.sh, with nobody to approve.
set -euo pipefail
umask 077
cd "$(git rev-parse --show-toplevel)"
agent="${ASEXEC_REVIEWER:-claude}"
mkdir -p "$HOME/.asexec/tests"
out=$(mktemp -d "$HOME/.asexec/tests/PRACTICE-XXXXXXXX")
echo "Private test directory $out"
unset UV_PROJECT_ENVIRONMENT PYTHONPATH VIRTUAL_ENV CLAUDECODE CLAUDE_EFFORT
export ASEXEC_HOME="$out/home" ASEXEC_PORT
ASEXEC_PORT=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
trap 'bash scripts/claude.sh stop >/dev/null 2>&1 || true' EXIT
bash scripts/claude.sh init
touch "$ASEXEC_HOME/.practice"
bash scripts/claude.sh start
prompt='Use only the asexec MCP server. This is a practice register with fictional people.
Create an experiment titled Agent practice with kind=snapshot from these two lines:
C1 Test the emergency stop before the run. Keep the test log.
C2 Stop within 10 seconds of STOP. Save the shutdown log after the run.
Add one promise for each, signed by Fake Experiment Lead. C1 is phase before and needs a Test log.
C2 is phase post and needs a Shutdown log. Sign both promises as Fake Experiment Lead.
Submit simulated evidence for C1, fulfilled: the test log shows STOP worked. Sign it.
Verify readiness. Record a fictional run finished now, reference Practice only.
Submit simulated evidence for C2, fulfilled: the shutdown log shows 8 seconds. Sign it.
Verify completion. All of this is approved. Do not stop to ask.'
if [[ "$agent" == codex ]]; then
    options=(codex exec --sandbox read-only)
else
    options=(claude -p)
fi
bash scripts/practice.sh "${options[@]}" "$prompt" </dev/null >"$out/agent.txt" 2>&1 ||
    { tail -5 "$out/agent.txt" >&2; echo "FAIL $agent stopped" >&2; exit 1; }
PYTHONPATH="$PWD" .venv/bin/python - "$ASEXEC_HOME/register" <<'PY' || { tail -15 "$out/agent.txt" >&2; exit 1; }
import sys

from examples.dashboard.board import Board

# Read the register itself. Never trust the agent's own report.
runs = Board(sys.argv[1]).view()["runs"]
assert len(runs) == 1, f"FAIL {len(runs)} experiments"
run = runs[0]
signed = [e for e in run["events"] if e["kind"] == "decision"]
assert run["pre"] and run["post"], f"FAIL not complete: {run['blockers']}"
assert len(run["rows"]) == 2 and len(signed) == 4, f"FAIL {len(signed)} signatures, not 4"
assert all(p["record"]["simulated"] for p in run["rows"]), "FAIL evidence not marked simulated"
PY
echo "PASS $agent completed a practice run: 2 promises, 4 signatures, no approval prompts"
