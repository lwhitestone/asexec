# Seven steps in one Google Doc

Run from the checkout root on Linux with Python 3.12+, uv and Codex CLI. This
example uses the existing Google Drive app in Codex. It adds no Python dependencies
to AsExec. The integration was exercised with Codex CLI 0.177.3 and AsExec 0.4.0b1.
Keep this checkout and CLI version for a whole run. Beta records are version-specific.

## Connect once

1. Install the Codex CLI if needed (`npm install -g @openai/codex@0.177.3`).
   Run `codex login` and use a ChatGPT account with Google Drive available.
2. In that account's app settings, connect Google Drive and authorize reading,
   creating and editing private files and Docs. Enable the app in Codex. Check
   `codex login status` and `codex features list` (apps enabled). Use `codex` to
   confirm the account can list its own Drive folders. The example needs the
   local app server's experimental `mcpServer/tool/call` interface and the
   Google Drive upload tool. An API key alone is insufficient.
3. Run `scripts/dev-setup.sh`. Keep credentials in Codex's own credential store.
   Use only synthetic data. Both the model service and Google receive demo content.
   The orchestration process has network access.

## Run

```sh
uv run python -m examples.google_docs_demo demo --work "$HOME/.local/state/asexec-demo"
```

Open the printed Doc URL. The initial plan comes from [plan.txt](plan.txt). For the
full-snapshot source, add `--source DOC_ID` on the first invocation. Only Step 1
is extracted. `--parent FOLDER_ID` places a dedicated owner-only folder beneath
an existing private folder instead of My Drive / ChatGPT. `--destination DOC_ID`
selects an existing **blank**, private Doc. Use a fresh work directory for each
demo. These options are stored on first use.

For a guided run, add `--pause`. To stop at a specific step and resume later,
use the same work directory. For example, in a fresh shell from this repository:

```sh
work="$(mktemp -d)"
uv run python -m examples.google_docs_demo demo --work "$work" --until 6
uv run python -m examples.google_docs_demo verify --work "$work" --phase pre
uv run python -m examples.google_docs_demo demo --work "$work"
uv run python -m examples.google_docs_demo verify --work "$work" --phase post
uv run python tests/google_docs_demo/audit.py "$work"
```

Verification prints JSON and exits 2 for a negative decision. After launch use
`post`. Another launch needs a new approved attempt. The audit reopens all seven
snapshots, downloads both versions, rechecks native signatures and content, and
compares the final live Doc. Inspect `final.pdf` as well.

**Safe reset** — set `work="$(mktemp -d)"` and start another demo. Retain the
old directory, private folder and Doc. For interrupted work, rerun the original
command. Inspect errors before retrying. Duplicate Drive names, conflicting
edits, missing records and uncertain executions stop progress. Do not delete
keys, edit the journal or relaunch an uncertain attempt.

## How it works

- [agent.md](agent.md) drives `codex exec` on the current plan and register.
  The model maps clauses to topics and evidence contracts. John accepts the
  exact proposal. Use `sync --work "$work"` in place of `demo --work "$work"`
  to propose a revision after an edit. Edit between headings in the plan and
  register. Each promise takes two lines, with fields separated by vertical
  bars. Put unrelated writing after **Personal notes**. Avoid suggestions,
  links in inputs, or extra tabs. Formatting is outside the signed text.
- Only the two reviewed scenario profiles have automated evidence policies.
  Unmapped edits are retained for review and block automatic approval. Extend
  [policy.py](policy.py) and the evidence rules with tests before supporting a
  new duty or target. The scripted acceptance path expects the supplied plan.
  The clone edit invalidates every old decision. Even unchanged duties receive
  new signatures. P2 requires Jane and Alex to review synthetic isolation checks.
  Nobody signs for, contacts or tests Epoch.
- [Workflow](workflow.py) exposes the same local operations to an interactive
  caller. Start with `demo --work "$work" --until 2` to review and display
  the first register before requesting signatures. Inside
  `with Google() as g:` from [google.py](google.py), construct
  `app = Workflow(work, g)` and use one writer. `sync()` returns a proposal
  `s`. John uses `accept("john", digest(s))` with `digest` from policy.
  `request(s["version"])` returns requests by actor. Each actor calls
  `respond(actor, requests[actor], approve=True)` or declines. `publish()`
  reconciles Drive by deterministic names. Use
  `check_records(s["experiment"], s["setup"], "pre", s["run"])`.
  `launch()` rechecks before the fixed local sum. After a controlled stop
  (`launch(stop=True)`) or unknown attempt, `restart_review("john", correction)`
  proposes a new run requiring review, fresh checks and all signatures.
- Use `report("john", exceptions={"P7": "violated"})` for a simulated violation,
  or omit exceptions for ordinary fixture results. Proposed observations require
  explicit review with an exceptions mapping. Call `fulfill(actor)` per actor,
  then `publish()` and `check("post")`. These operations accept `run=` to close
  a frozen execution after a later proposal. See [acceptance.py](acceptance.py)
  for the complete sequence including rendering.
- Each actor's preregistration signs their per-promise decisions, the exact
  plan/configuration and preflight files, and one future item covering their
  itemized outcomes. Pre-run verification selects format, selfsig and content.
  Each actor's postregistration fulfills only their own preregistration with
  the run report. Closeout also selects chain, keyconsist and complete.
  Native accounting can pass for blocked or violated outcomes. The application
  reports accounting and fulfillment separately. No deadline or time witness
  is used. Local timestamps are observations.
- The work directory holds private `keys/`, `session.json` (events, versions
  and provenance), `manifest.json` (signed paths, SHA-256, actors, promises,
  runs and Drive IDs), `files/`, `runs/` and `step-01.json` through
  `step-07.json`. Keep it private. Only the explicitly selected record files
  are staged for upload via Codex. The caller checks the inventory and reads
  back the bytes itself. Google access controls do not make files immutable.

All actors are fictional and controlled by one operator. AsExec verifies
records. The demo checks required assertions and honors false. No scientific
conclusions, real consent, OS isolation or adversarial containment test follows.

## Tests

```sh
uv run pytest -q tests/google_docs_demo
ASEXEC_LIVE_DIR="$(mktemp -d)" uv run pytest -v tests/google_docs_demo/test_live.py
scripts/check.sh
uv build
```

The first command skips the live boundary test without `ASEXEC_LIVE_DIR`.
Set it to a fresh private directory for the full suite to include that test.
Optionally export `ASEXEC_SOURCE` for the live integration test. The seven-step
acceptance run and independent audit above are separate from pytest.
