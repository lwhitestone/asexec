# AI Evaluator · two-way dashboard and MCP tests

Run the same risk plan twice. In the first test MCP makes every change and a signed-in
browser watches. In the second test Chromium makes every change through the UI and a
separate MCP client checks every save. Both stop at the first mismatch.

## Copy to an agent

Give one coordinator the [master prompt](AGENT_PROMPTS.md#master-prompt) to
run all tests and compare the results. To assign tests individually, copy
[Agent 1 for MCP writes](AGENT_PROMPTS.md#agent-1),
[Agent 2 for UI writes](AGENT_PROMPTS.md#agent-2) or
[Agent 3 for independent signing](AGENT_PROMPTS.md#agent-3).
[Agent 4](AGENT_PROMPTS.md#agent-4) checks setup and importing with the real launcher and model.

## Choose the active harness

There is no default. Use the client running your session. In Codex run
`HARNESS=codex`. In Claude Code run `HARNESS=claude`. Pass that choice explicitly
to the commands below. If you cannot identify or run the client, report BLOCKED.
Never substitute a different client because it is installed or signed in.

SETUP, PRACTICE, IMPORT and MCP handoffs require `--harness codex` or `--harness claude`.
The selected client handles signing sessions, drafting, evidence review and the
independent MCP import. A previous `ASEXEC_REVIEWER` setting cannot select the
test harness. The two automatic replays have no model dependency.

## Run directly

```bash
bash tests/google_docs_demo/team_sync/run.sh MCP
bash tests/google_docs_demo/team_sync/run.sh UI
bash tests/google_docs_demo/team_sync/run.sh SETUP --harness "$HARNESS"
bash tests/google_docs_demo/team_sync/run.sh PRACTICE --harness "$HARNESS"
bash tests/google_docs_demo/team_sync/run.sh IMPORT --harness "$HARNESS"
bash tests/google_docs_demo/team_sync/run.sh IMPORT --harness "$HARNESS" --doc "GOOGLE_DOC_LINK"
bash tests/google_docs_demo/team_sync/run.sh IMPORT --harness "$HARNESS" --doc "THROWAWAY_DOC_LINK" --write-doc
```

| Test | What is real | What it does not prove |
| --- | --- | --- |
| MCP, UI | Gateway, browser, MCP, practice signatures | Importing. The promises are supplied. |
| SETUP (Codex) | Fresh checkout, foreground practice launcher, dashboard and MCP codes, Codex MCP configuration, crash, restart and port change | Interactive sign-in or cloud backup |
| SETUP (Claude Code) | Launcher, fresh checkout, codes, MCP registration, backup file, crash, restart and port change | Accepting the trust prompt or storing a backup in an Artifact |
| PRACTICE | One session of the selected client completes the two-promise run through the practice launcher without prompts | Drafting promises or real signatures |
| IMPORT | Launcher, model, browser clicks, people's own key files, AI evidence check, then a separate session of the selected client importing through MCP | Wording quality. A person must read the promises. The evidence text is invented. |
| IMPORT --doc | All of the above up to the draft, from a Google Doc. Read only | Anything after the draft |
| --write-doc | The Doc flow to the end. Edits the Doc, and the promises must follow with no clicks. With a view-only Doc, checks the private copy instead | Real experiment evidence. It is invented. |

`--write-doc` needs a throwaway Doc that holds only these three lines. The test removes what
it added. To test view-only, lock the Doc in Google Docs first. Delete the private copy after.

```text
C1 Before testing, the CEO approves this plan.
C2 Before the run, the Experiment Lead tests the emergency stop and keeps the test log.
C3 After the run, the Safety Reviewer confirms the system stopped within 10 seconds and saves the shutdown log.
```

Sign in to the selected client before PRACTICE and IMPORT. Pasted text in Codex needs no
Claude Code installation or login. Google Doc access separately uses the Codex
Drive connection. Only pass a link with permission to send that plan to the
selected model.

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
The MCP and UI tests use a fixed copy of the sample plan. They do not need Google access,
a paid agent, a hosted database or an existing team server. All evidence and
the run finish are fictional. No model, external experiment or partner is contacted.

For the short STOP exercise, run either or both commands.

```bash
bash tests/google_docs_demo/team_sync/run.sh MCP --short
bash tests/google_docs_demo/team_sync/run.sh UI --short
```

| Practice case | Roles | Promises | Promise signatures | Before evidence signatures | After evidence signatures | MCP / UI checkpoints |
|---|---:|---:|---:|---:|---:|---:|
| [Full C1–C10](full.json) | 8 | 15 | 22 | 11 | 6 | 45 / 60 |
| [Short STOP check](short.json) | 1 | 2 | 2 | 1 | 1 | 10 / 12 |

The short case uses 8 seconds against a 10-second limit. The full case divides
the plan into three approval-only promises, eight before-run checks and four
after-run reports. Each fixture supplies the source lines, expected promises,
signers and sample observations. The order of promises sets P1, P2 and so on.

## Use each person's own agent for signatures

For a human-directed rehearsal with separate local agent sessions on the same
machine, start the coordinator and leave it running.

```bash
bash tests/google_docs_demo/team_sync/run.sh MCP --handoffs --harness "$HARNESS"
```

The coordinator creates the register over MCP, which requests the signatures.
At each WAIT line, open the printed `start-Fake-...` launcher in another
terminal or reuse that role's existing session in the selected harness. Keep one session per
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

Each launcher starts the explicitly selected client with that role’s local
`asexec_practice` server. Verify the pending read, exact packet and returned
revision for every turn, including after a session resumes.

Use only trusted test agents. The gateway gives all grants administrator
access. Practice keys live on the test host and practice decisions use
`fakeChoice`. The tests reject administrator signatures for another role.
The rehearsal does not establish real human consent.

## What the checks prove

1. Use the supplied fixture promises. MCP saves them with the source in a snapshot.
   The UI test saves the plan without drafting, through the page's own save function,
   then adds each promise with the real form. `IMPORT` tests the **Add plan** form.
2. Confirm every save requested the commitments, and check each role's exact packet before it signs.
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
