# AsExec test prompts for agents

Copy the [master prompt](#master-prompt) to one coordinator, or give each agent
its own prompt. Each block stands alone. The [test guide](README.md) covers setup,
the [signer prompt](README.md#use-each-persons-own-agent-for-signatures) and results.

| Assignment | Who makes changes | Who checks each save |
| --- | --- | --- |
| [Agent 1](#agent-1) | MCP clients | Open dashboard |
| [Agent 2](#agent-2) | Browser sessions | Read-only MCP queries |
| [Agent 3](#agent-3) | MCP coordinator and eight independent signing sessions | Open dashboard |
| [Agent 4](#agent-4) | Selected launcher, browser and a separate agent session | MCP queries and the dashboard |

## Select the harness explicitly

Use the harness running the assignment. For Codex, set `HARNESS=codex`. For Claude Code,
set `HARNESS=claude`. There is no default. Do not infer a choice from an installed
binary, an existing login or an old environment variable. If the harness is unknown
or unsupported, stop and report BLOCKED. Never switch clients to make a test pass.
The automated MCP and UI replays use no agent model.

## Master prompt

```text
Coordinate all four AsExec simulations and give me one report.
Identify the active harness explicitly (Codex = codex, Claude Code = claude).
Pass that selection to every agent. Require --harness for signing handoffs,
SETUP, PRACTICE and IMPORT. There is no default or fallback. Report an unknown,
unavailable or unsupported harness as BLOCKED. Never switch to a different client.

Clone https://github.com/jifflund/asexec.git in a fresh directory on branch
feat/google-docs-seven-step-demo. Record the full SHA from git rev-parse HEAD.
Read AGENT_PROMPTS.md and README.md under tests/google_docs_demo/team_sync/.
Give each agent its assignment from AGENT_PROMPTS.md and the same full SHA.
Verify their reported SHAs match before comparing runs.

1. Run Agent 1 (MCP writes) and Agent 2 (UI writes) in parallel on separate
   practice registers. If delegation is unavailable, run both commands
   yourself and identify who ran them.
2. Then run Agent 3 (independent signatures) on a host that can launch
   separate local signing sessions. Keep its register and credentials on
   that host. If this is unavailable, mark Agent 3 BLOCKED and explain why.
3. Run Agent 4 (setup and plan import). Ask the user for a Google Doc link if none was
   given. Without one, report the Google Doc import as NOT TESTED.
4. Use the full C1–C10 fixture for Agents 1 to 3. Leave the live team, Google Doc,
   application and tests untouched. Use only the runner's private databases.
5. For Agents 1 to 3 check result.json, every sync.jsonl entry, signatures.csv and the two
   screenshots for each completed run. Require exit 0, all checks passing
   (45 / 60 / 45 respectively), 15 promises, 8 signing accounts, 39 signatures
   (22 commitments, 11 before, 6 after), zero pending and both gates green.
   Compare outcomes by promise, signer and stage. Run IDs, timestamps and
   revisions can differ. Require confirmation of eight independent sessions
   for Agent 3. Automated practice signatures alone cannot prove this.
6. Return a table with one row per test showing PASS, FAIL or BLOCKED, SHA,
   exit code, checks passed/expected, signatures, pending, Ready to run,
   Fully complete and links to the requested evidence. For any problem give
   the first failed action, last verified revision and observed mismatch or
   missing prerequisite. Report overall PASS only if all four pass.
   Agents 1 to 3 supply finished promises. Never cite them as evidence that
   importing a link or drafting promises works.

The owner has already approved every practice promise, evidence item and
signature in these tests. Do not stop to ask for them.

Keep results separate by assignment. Never share codes, tokens, keys,
launcher scripts or entire output directories. Label all runs as simulations.
```

## Agent 1

```text
Test AsExec using MCP for every change and the open UI for verification.

Clone https://github.com/jifflund/asexec.git on feat/google-docs-seven-step-demo
in a fresh directory. Check out the coordinator's SHA if supplied. Record
git rev-parse HEAD. Read tests/google_docs_demo/team_sync/README.md, install
missing prerequisites and run from the repository root:

bash tests/google_docs_demo/team_sync/run.sh MCP

Use the fixed Gemini sample plan (C1–C10) and eight practice identities.
Verify import, assignments, each commitment, before-run evidence and its
signatures, readiness, simulated finish, after-run evidence and its signatures.
Keep the observer open. Verify each saved change appears without a manual
reload. Check that both gates turn green only after their requirements pass.

Expect exit 0, 45 passing checks, 15 promises, 39 signatures, zero pending,
Ready to run Yes and Fully complete Yes. Report the SHA, exit code, any
delays or mismatches and the first failing step and last verified revision
if applicable. Return available result.json, sync.jsonl, signatures.csv,
green.png and report.png. Use only the private practice register. Do not
change code or data to force a pass. Never share credentials or keys.
```

## Agent 2

```text
Test AsExec using the browser for every change and MCP for verification.

Clone https://github.com/jifflund/asexec.git on feat/google-docs-seven-step-demo
in a fresh directory. Check out the coordinator's SHA if supplied. Record
git rev-parse HEAD. Read tests/google_docs_demo/team_sync/README.md, install
missing prerequisites and run from the repository root:

bash tests/google_docs_demo/team_sync/run.sh UI

Use the fixed Gemini sample plan (C1–C10) and eight practice identities.
Verify the UI saves the import and each promise. Check assignments, approvals
under each role, before-run evidence and signatures, readiness, simulated
finish, after-run evidence and signatures. After each save, verify MCP's
experiment, pending, checks and history queries agree with the browser.
Use MCP only for reads. Check the final audit against MCP history and rows.

Expect exit 0, 60 passing checks, 15 promises, 39 signatures, zero pending,
Ready to run Yes and Fully complete Yes. Report the SHA, exit code, any
delays or mismatches and the first failing step and last verified revision
if applicable. Return available result.json, sync.jsonl, signatures.csv,
green.png and report.png. Use only the private practice register. Do not
change code or data to force a pass. Never share credentials or keys.
```

## Agent 3

```text
Use the current harness explicitly. Set HARNESS=codex in Codex or HARNESS=claude
in Claude Code. If unknown or unavailable, report BLOCKED. Never switch clients.
Coordinate the full AsExec practice run with one independent local signing
agent session per role. All eight sessions need access to the same host's
loopback server. If unavailable, report BLOCKED and explain the limitation.
Do not substitute automatic approvals or sign for another role.

Clone https://github.com/jifflund/asexec.git on feat/google-docs-seven-step-demo
in a fresh directory. Check out the coordinator's SHA if supplied. Record
git rev-parse HEAD. Read tests/google_docs_demo/team_sync/README.md,
especially "Use each person's own agent for signatures". Install missing
prerequisites and run from the repository root:

bash tests/google_docs_demo/team_sync/run.sh MCP --handoffs --harness "$HARNESS"

Keep the coordinator running. At each WAIT, use the printed role launcher
or reuse that role's existing session. Give it the README prompt under “Use each person’s own agent for signatures”
and the current review instruction. Only the requested role may act. Have
it check its pending assignment and compare the exact signing packet with
next.json before approving that one item through asexec_practice. Stop on a
mismatch. Wait for the dashboard check before dispatching the next request.

Track the role, promise, stage and returned revision for each approval.
Verify readiness after the before-run evidence and completion after the
simulated finish and after-run evidence. Expect exit 0, 45 passing checks,
15 promises, eight independent signing sessions, 39 signatures, zero pending
and both gates green. Report the SHA, exit code, session count by role,
any mismatch, first failing step and last verified revision. Return available
result.json, sync.jsonl, signatures.csv, green.png and report.png. Use only
the private practice register. Leave the code and tests unchanged. Keep
codes, keys, launchers and the full output directory private.
```

## Agent 4

```text
Test setting up AsExec and importing a risk plan the way a new user would.
Set HARNESS=codex in Codex or HARNESS=claude in Claude Code. Use the same harness
for setup, practice, drafting, evidence review and the separate MCP import session.
There is no default. If unknown or unavailable, report BLOCKED. Never switch clients.

Clone https://github.com/jifflund/asexec.git on feat/google-docs-seven-step-demo
in a fresh directory. Check out the coordinator's SHA if supplied. Record
git rev-parse HEAD. Read tests/google_docs_demo/team_sync/README.md and run
from the repository root:

bash tests/google_docs_demo/team_sync/run.sh SETUP --harness "$HARNESS"
bash tests/google_docs_demo/team_sync/run.sh PRACTICE --harness "$HARNESS"
bash tests/google_docs_demo/team_sync/run.sh IMPORT --harness "$HARNESS"

If you have a Google Doc link, also run:

bash tests/google_docs_demo/team_sync/run.sh IMPORT --harness "$HARNESS" --doc "GOOGLE_DOC_LINK"

Add --write-doc only if the user says the Doc is a throwaway. It edits the Doc.

PRACTICE must finish with two promises, four signatures and both gates green.
IMPORT uses the selected model and can take a few minutes. Do not supply promises or
substitute a fixture. Expect exit 0 and a PASS line for every step. Read
import.png and compare the promises with the plan. Report the harness, SHA, exit
codes, every PASS or FAIL line, promise and clause counts, seconds and any
promise that looks wrong. Report a missing link as NOT TESTED, never as a pass.
Return result.json and import.png. Never share credentials or keys.
```

For a repeat of the original automated tests, give the agents the baseline
SHA `9c5d1ea5050c7e9f43522fdcb99c4e1fbd1a3f27` along with the copied prompts.
That revision predates this prompt file.
