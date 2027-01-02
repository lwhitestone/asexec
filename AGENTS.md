# Agent instructions

## Set up AsExec

Follow [SETUP.md](SETUP.md). Use only the section for the client you are running in.
Do not ask for an API key or mix the two sections.

**If you are Claude Code**

1. Run `bash scripts/claude.sh setup`. It is safe to rerun.
2. Check `bash scripts/claude.sh status` and `claude mcp list`. Expect **asexec** connected.
   If it says the workspace has no persisted trust, the user must reopen Claude Code here
   and accept the trust prompt. Do not edit `~/.claude.json` to skip it.
3. Save a checkpoint with the steps below.
4. Tell the user to do steps 2 and 3 of the Claude Code section themselves.

Say plainly that the live database is local and the subscription holds encrypted backups.
Do not extract Claude's login token or try to enable Artifacts in `claude -p`.

**If you are Codex**

1. Run `ASEXEC_REVIEWER=codex bash scripts/practice.sh start` in the background, unless it is already running on 8787.
2. Tell the user to do steps 2 and 3 of the Codex section themselves. Step 3 opens a new session.

**Practice is pre-approved.** In a practice register, and in the tests below, the owner has
already approved importing plans, editing promises, submitting simulated evidence and signing
as the fictional people. Do not stop to ask for these, even where a practice guide says to
wait for approval. This never covers a real team register, a real person's signature, or
deleting.

**Both:** never print or read `*.code`, `storage.key` or token files into chat. Ask before
starting over. Use `setup --team "Name"` only if the user says it is for a real team.

## Save a checkpoint

Claude Code only. This needs an interactive Claude Code session with the Artifact tools.

1. Run `bash scripts/claude.sh checkpoint`. It writes `~/.asexec/claude/checkpoint.json`.
2. Read the Artifact ID from `~/.asexec/claude/artifact`. If that file is missing, publish
   `examples/dashboard/claude/index.html` as a new private Artifact titled "AsExec checkpoints".
   Declare `{"db":{"rules":[{"path":"registers","read":"owner","write":"owner"}]}}` and save
   its ID in that file. Never share the Artifact or commit its ID.
3. Write the checkpoint file to the document `registers/DATABASE`, where DATABASE is the
   `database` value in `~/.asexec/claude/register/storage.json`. Upload from the file, never by
   copying its text. To replace a checkpoint, read the document first and pass its version.
4. Read the document back to a file and run `bash scripts/claude.sh verify FILE`.
   Report success only if it says the checkpoint matches. If the register changed meanwhile,
   start again from step 1.

## Checks

`bash scripts/check.sh`, and `uv run --extra team pytest tests/google_docs_demo/test_team.py`
for the gateway.

For isolated MCP and dashboard tests, use the
[coordinator and individual agent prompts](tests/google_docs_demo/team_sync/AGENT_PROMPTS.md).
Use the active harness explicitly for tests. In Codex set `HARNESS=codex`.
In Claude Code set `HARNESS=claude`. There is no default or automatic fallback.
Report BLOCKED if the harness is unknown or unavailable. For Agent 3 run
`bash run.sh MCP --handoffs --harness "$HARNESS"`. After changing setup, importing
or signing, also run `bash run.sh SETUP --harness "$HARNESS"`,
`bash run.sh PRACTICE --harness "$HARNESS"` and
`bash run.sh IMPORT --harness "$HARNESS"` from that directory.
They use the real launcher and model. Unit tests alone have missed broken imports.
The test runner starts its own practice server. These tests need no persistent
client setup or backup.
