# AI Evaluator · two-way dashboard and MCP tests

Run the same risk plan twice. In the first test MCP makes every change and a signed-in
browser watches. In the second test Chromium makes every change through the UI and a
separate MCP client checks every save. Both stop at the first mismatch.

## Copy to an agent

### Test 1 · MCP writes, UI checks

```text
In the AsExec checkout, read tests/google_docs_demo/team_sync/README.md.
Record git rev-parse HEAD, then run
bash tests/google_docs_demo/team_sync/run.sh MCP
Use the full C1–C10 practice plan and the eight separate practice identities.
Keep the observer tab open. Do not manually reload it or repair the board.
Confirm 46 passing checkpoints, 39 signatures, no pending requests,
Ready to run Yes and Fully complete Yes. Return the commit, exit code,
result.json, green.png and the last sync.jsonl line. If it fails, report
the first failing action and last verified revision. Never share codes or keys.
```

### Test 2 · UI writes, MCP checks

```text
In the AsExec checkout, read tests/google_docs_demo/team_sync/README.md.
Record git rev-parse HEAD, then run
bash tests/google_docs_demo/team_sync/run.sh UI
Use a new full practice register. All edits and approvals must use the
browser. Use MCP only to read back each saved change. Confirm 61 passing
checkpoints, 39 signatures, no pending requests and two green Yes statuses.
Return the commit, exit code, result.json, green.png and the last sync.jsonl
line. If it fails, report the first failing action and last verified revision.
Never share codes or keys.
```

## Setup and variants

Use Bash, Git, uv, Python 3.12–3.14 and Chromium's system dependencies on Linux,
WSL or macOS. From the repository root, run either command above. The launcher
installs the locked team dependencies into a separate environment and installs
Playwright Chromium if missing. Linux machines missing system libraries may need
an administrator to install Playwright's Chromium dependencies. Headless is the
default. Add `--headed` on a desktop to watch. Keep the observer visible.

Each run starts its own loopback server on a free port, with fresh practice
keys, one grant per role, a separate observer and a private SQLite register.
The CLI provisions the test and starts the server. The test stops it on exit.
The tests use a fixed copy of the sample plan. They do not need Google access,
a paid agent, a hosted database or an existing team server. All evidence and
the run finish are fictional. No model, external experiment or partner is contacted.

For the short STOP exercise, run either or both commands.

```bash
bash tests/google_docs_demo/team_sync/run.sh MCP --short
bash tests/google_docs_demo/team_sync/run.sh UI --short
```

| Practice case | Roles | Promises | Promise signatures | Before evidence signatures | After evidence signatures | MCP / UI checkpoints |
|---|---:|---:|---:|---:|---:|---:|
| [Full C1–C10](full.json) | 8 | 15 | 22 | 11 | 6 | 46 / 61 |
| [Short STOP check](short.json) | 1 | 2 | 2 | 1 | 1 | 11 / 13 |

The short case uses 8 seconds against a 10-second limit. The full case divides
the plan into three approval-only promises, eight before-run checks and four
after-run reports. Each fixture supplies the source lines, expected promises,
signers and sample observations. The order of promises sets P1, P2 and so on.

## Use each person's own agent for signatures

For a human-directed rehearsal with separate local agent sessions on the same
machine, start the coordinator and leave it running.

```bash
bash tests/google_docs_demo/team_sync/run.sh MCP --handoffs
```

The coordinator creates the register and requests the signatures over MCP.
At each WAIT line, open the printed `start-Fake-...` launcher in another
terminal or reuse that role's existing Codex session. Keep one session per
role. Give that agent the prompt below. The coordinator waits up to 30 minutes
for each decision, checks it in the open browser and then announces the next
item. The default automated replay uses separate MCP clients for the same roles.

```text
Use only the asexec_practice MCP server for register operations. This is
a fictional practice decision. Read next.json in the launch directory.
Use get_screen with screen=pending, run and mine=true. Match the role,
promise, kind and revision. Read get_signing_packet for this run, promise
and kind without cover. Compare the decoded payload with expected in
next.json, including the plan, signer, text and any outcome and evidence.
If anything differs, stop and report it. Otherwise approve only this one
practice packet using submit_signature. Supply action with kind=decide,
a fresh UUID operationId, run, revision and fakeChoice containing id,
kind, decision=approve and the exact original payload string. Do not use
forSigner. Report the returned revision, then wait for the next turn.
Do not read credential files or private keys.
```

For another local Streamable HTTP MCP client, use the endpoint in
`next.json` and supply that role's code privately as a bearer token using
the client's secret configuration. For example, in the private output
directory, the following starts a Claude Code session for the CEO.

```bash
export ASEXEC_PRACTICE_ACCESS="$(<Fake-CEO.code)"
export ASEXEC_PRACTICE_URL="$(python3 -c 'import json; print(json.load(open("next.json"))["endpoint"])')"
claude --strict-mcp-config --mcp-config '{"mcpServers":{"asexec_practice":{"type":"http","url":"${ASEXEC_PRACTICE_URL}","headers":{"Authorization":"Bearer ${ASEXEC_PRACTICE_ACCESS}"}}}}'
```

Use only trusted test agents. The gateway gives all grants administrator
access. Practice keys live on the test host and practice decisions use
`fakeChoice`. The tests reject administrator signatures for another role.
The rehearsal does not establish real human consent.

## What the checks prove

1. Import only the fixture source. MCP creates a snapshot with its promises.
   The UI saves the plan and adds the promises individually.
2. Request all commitments and check each role's exact packet before it signs.
   Shared duties stay pending until every listed signer approves.
3. Save the before-run evidence and request signatures in one transaction.
   Check that readiness stays false until the last required signature.
4. Verify readiness, record a fictional finish with the current UTC time and
   verify that completion still awaits the after-run evidence.
5. Submit the after-run report, sign each assignment and recheck completion.
   Compare the dashboard's downloaded audit with MCP history and all rows.

Each checkpoint compares the browser's own response with MCP experiment,
pending, checks and history queries. It checks the rendered title, text,
signers, receipt times, pending indicators, evidence and both status pills.
The MCP test waits up to 12 seconds for the open page's ordinary refresh and
checks it never reloaded. A batch evidence save is one observable checkpoint.
Simulated labels remain visible when both status pills turn green.

## Results

The terminal prints the private output directory under `~/.asexec/tests/`.
Use `--out /absolute/new/directory` for another fresh location outside Git.
Each successful run writes `result.json`, `sync.jsonl`, `green.png`,
`report.png`, `signatures.csv` and `audit.json`. On failure, inspect the last
checkpoint, the error and `server.log`. The output directory also contains
access codes and practice signing keys. Never upload the whole directory.
