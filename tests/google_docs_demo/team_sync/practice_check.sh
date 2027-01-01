#!/usr/bin/env bash
# One agent completes a whole practice run through scripts/practice.sh, with nobody to approve.
set -euo pipefail
umask 077
cd "$(git rev-parse --show-toplevel)"
case "${1:-}" in
    codex|claude) agent=$1 ;;
    *) echo "Pass codex or claude explicitly." >&2; exit 2 ;;
esac
mkdir -p "$HOME/.asexec/tests"
out=$(mktemp -d "$HOME/.asexec/tests/PRACTICE-XXXXXXXX")
echo "Private test directory $out"
unset UV_PROJECT_ENVIRONMENT PYTHONPATH VIRTUAL_ENV CLAUDECODE CLAUDE_EFFORT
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
export ASEXEC_REVIEWER="$agent"
PYTHONPATH="$PWD:$PWD/tests/google_docs_demo/team_sync" uv run --locked --extra team python - "$out" "$agent" "$prompt" <<'PYTHON'
import socket
import subprocess
import sys
from pathlib import Path

from examples.dashboard.board import Board
from practice_gateway import PRACTICE, environment, gateway

out, agent, prompt = Path(sys.argv[1]), *sys.argv[2:]
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
options = {
    "codex": ["exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
              "--sandbox", "read-only", "--disable", "shell_tool", "--disable", "apps",
              "--cd", str(out), "--json"],
    "claude": ["-p"],
}
with gateway(out, port, agent), (out / "agent.txt").open("w") as log:
    result = subprocess.run(
        [*PRACTICE, agent, *options[agent], prompt],
        env=environment(out, port, agent),
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=subprocess.STDOUT,
        timeout=1800,
    )
    if result.returncode:
        sys.exit(f"FAIL {agent} stopped. See private agent.txt")
# Read the register itself. Never trust the agent's own report.
runs = Board(out / "home/register").view()["runs"]
assert len(runs) == 1, f"FAIL {len(runs)} experiments"
run = runs[0]
signed = [e for e in run["events"] if e["kind"] == "decision"]
assert run["pre"] and run["post"], f"FAIL not complete: {run['blockers']}"
assert len(run["rows"]) == 2 and len(signed) == 4, f"FAIL {len(signed)} signatures, not 4"
assert all(p["record"]["simulated"] for p in run["rows"]), "FAIL evidence not marked simulated"
PYTHON
echo "PASS $agent completed a practice run: 2 promises, 4 signatures, no approval prompts"
