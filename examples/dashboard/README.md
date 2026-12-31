# Experiment dashboard

One operator can manage a team register from the browser or from the
[agent CLI](#agent-commands). Signers can work offline. The same workspace
stores the requests, signed decisions, evidence and history.
Use this for a new register. Existing Google Docs signing sessions keep
their [document workflow](../google_docs_demo/README.md).

## Start locally

Follow [Connect once](../google_docs_demo/README.md#connect-once) to set up
Python, the Codex CLI and Google Drive. From the checkout root on Linux, run

```sh
umask 077
export BOARD="$HOME/.asexec/experiments"
uv run python -m examples.dashboard --workspace "$BOARD"
```

Open the private loopback link printed by the server. Leave the terminal open.
Reuse the same directory across runs. The link contains a fresh access token.
The dashboard removes it from the address bar and retains it in the current tab.
The operator uses the local OS account. There is no separate dashboard password.
Anyone with access to that account or the private workspace is trusted as
an administrator. Keep team private keys on separate signer devices.

## Workflow

| Button | What to do |
| --- | --- |
| Add plan | Enter a name and a single-tab Google Docs link. Choose Team or Demo. Each submission starts a distinct experiment. |
| 1 Extract | Have the connected Codex agent read the plan and propose promises, source references, signers, deadlines and evidence. Fresh reviews must agree three times in a row. Check the notes and compare the list to the document. |
| 2 Request | Edit assignments and timing, then accept the entire register and request promise signatures. Check the Requests list. No email is sent. |
| 3 Sign promises | Review and approve or decline each assigned promise. A signature-only approval needs no evidence. Every post-run promise must also be signed now. |
| 4 Pre-run evidence | Record the outcome and observed facts for each pre-run check. Inspect the report and accept it to request evidence signatures. Team evidence is screened by Codex. |
| 5 Sign pre-run | Review and sign the pre-run evidence. Signing a failed check records the failure. |
| 6 Check readiness | Verify the source and signatures. Resolve any gaps. Launch remains blocked. |
| 7 Post-run evidence | In Team, record the ID, end time and report reference for an independently authorized, completed run. In Demo, start a simulation. This freezes pre-run inputs. Record and review the evidence, then request signatures. |
| 8 Sign post-run | Verify each outcome and the run reference, then sign or decline. |
| 9 Verify | Check the document, public keys, decisions and report. Review remaining failures. Simulation verification stays separate from real post-run completion. |

Expand **Source** to compare a promise with the original line or clause.
When editing a promise, type a name or title, press Enter, and type a comma
to choose another signer. Source labels also match words in the plan.

Accepting the register in **Request** appends a versioned snapshot
of duties, signer names, timing and evidence requirements to the linked Doc.
Anyone who can read it can see these details. Check its sharing settings first.
With view-only access, the agent uses a private copy in My Drive. Open **Plan**
to see the original and the copy. A failed or conflicting write stops the
request. The original plan remains the source for signature verification.
Each accepted version is published once. Live decisions, evidence and edits
stay in the dashboard.

Green means complete. Amber means work is due. Gray means a real run has
yet to finish. Both status buttons open the detailed checks.
**Auto-sync on** checks for saved changes every three seconds while the
page is visible, pausing during edits. Reloading fetches the current saved
data. Use **Retry sync** after a connection error. The source Doc is checked
at workflow actions, independently of this automatic refresh.

During an action the panel shows the current task and elapsed time. Wait for
the completion message or review the error before continuing.

Press 0 to view the plan or 1–9 to open a step. Hover a button for help.
On an editable register press **+** (Shift and = on a US keyboard), keypad
**+** or **N** to add a promise. These shortcuts pause while typing in fields.
Use D on Experiments to add a plan, P for People, arrow keys to move,
Enter to open, and ? for all shortcuts. Dialogs underline their shortcuts.
To correct a pending decision, finish or decline the request, then request
again after review. A re-request after a decline reopens that row for all
its signers. Signed negative outcomes need corrected evidence and new signatures.

**Pre-run complete** requires all current promise approvals, passing pre-run
checks and every required evidence signature. **Post-run complete** also
requires a recorded real run and passing signed post-run evidence.
The dashboard verifies signed claims. Operators and signers are responsible
for checking that the event actually happened, that linked material is genuine
and that any external execution policy has been followed. Nothing here
authorizes or starts a real experiment.

### Demo

Choose Demo in **Add plan**. Use the ten fictional names in People or edit the
assignments. At the first signing step choose the separate
`asexec-demo-keys.json` file supplied with this preview. It stays in this
browser tab until reload. Select decisions individually or select all approvals,
then click **Sign selected**. The browser signs with Ed25519 and sends decisions
and signatures. Use **Fill simulated evidence** for missing entries only.
These shared demo keys can represent any fictional signer. They confer no
team authority. Do not use them as personal keys.

### Team

1. Each signer runs `uv run asexec keygen --out my-key` on their own device.
   Alternatively, on a trusted device use **People & keys → Generate key pair**.
   Save both files. The browser creates Ed25519 keys locally in AsExec JSON format.
   Protect the unencrypted private file. Use its filename in place of `my-key`.
   Only the public file belongs in the directory.
   Keep `my-key` private. Share only `my-key.pub` with the operator.
2. The operator can upload their own public file, name and job title in
   **People & keys**. To stage each teammate's file use
   `uv run python -m examples.dashboard.agent --workspace "$BOARD" enroll "Morgan Lee" "Safety lead" Morgan.pub`.
   A name or key upload alone grants no authority.
3. The administrator checks the full key ID with that person over an independent
   trusted channel and runs
   `uv run python -m examples.dashboard.agent --workspace "$BOARD" approveKey "$KEY_ID"`.
   Use `revokeKey` with the same arguments to revoke. A replacement suspends
   the previous key immediately and needs fresh approval. Historical decisions
   remain available. Before recording a run, collect fresh signatures for affected decisions.
   After that point pre-run approvals cannot be replaced. An invalidated
   prerequisite leaves the gates closed and its history available.
4. The operator exports each request from the signing step and transfers it
   through an approved internal channel. The signer checks the exact person,
   action, promise, experiment, version, evidence and run reference. On their
   machine, from the same checkout, they run

   ```sh
   uv run python -m examples.dashboard.sign request.json --key my-key --out decision.json
   ```

   Type `approve` or `decline` after review. Use a distinct output filename
   per request. Return only the decision files. The operator selects them in
   the corresponding signing step and clicks **Verify & submit**.
5. A wrong key, altered decision or stale request fails verification. The
   signature establishes use of the enrolled key. Identity depends on the
   administrator verifying who controls it. The signed time is the signer's
   clock. History also records server receipt time.

### People and keys

Open a person to change their name or title, replace or revoke a public key,
or delete their profile. A changed approved profile or replacement team key
requires fresh administrator approval. Renaming does not transfer existing
promise assignments. Review those promises before reassigning them.
Revocation disables the key. Deletion also removes the person from the active
list. People history and affected experiment records retain previous decisions.
Deleting a profile does not erase the private key on the signer's device.

### Changes and history

Open a row to add a comment, inspect every field or request deletion. Give
a reason and choose an assigned signer. The row remains visible and blocks
completion until the requester withdraws or the reviewer signs a decision.
An approved deletion leaves a visible entry below the table. Adding, editing
or deleting a promise creates a new register version. All promise signatures
and evidence must be collected again. A corrected evidence entry invalidates
that row's evidence signatures. A comment changes no approvals.

Use **History** to filter events or export the complete experiment JSON.
**Edited & deleted** shows prior text and reasons. The record contains signer
decisions, requests and timestamps. The workspace owner can change local files.
Use access controls, backups and a separate append-only archive for independent
audit retention. A changed source detected during verification requires a new
register. Only accepted snapshots are appended to the document.

## Agent commands

Run in the same private workspace. The open browser checks for updates every
three seconds. Close a dialog to see a newer revision. Submitting a stale
revision fails. Each command below reads a new snapshot or writes one action.

```sh
uv run python -m examples.dashboard.agent --workspace "$BOARD" view
uv run python -m examples.dashboard.agent --workspace "$BOARD" do < action.json
uv run python -m examples.dashboard.agent --workspace "$BOARD" packet "$RUN" P1 "Morgan Lee" promise > request.json
```

For **Add plan** supply `{"kind":"document","url":"<Google Docs URL>","title":"Alarm test","demo":false}`.
For subsequent actions include the current `run` ID and **run** `revision` from
`view`, for example `{"kind":"extract","run":"<id>","revision":1}`.
Read the returned register before taking another step. Wait for the human's
review at each acceptance or decision.

| kind | Additional fields |
| --- | --- |
| extract, verifyPre, verifyPost | None |
| request | phase of promise, before or post, and accept set to true after review |
| decide | decisions array of the returned signed decision objects |
| result | id, outcome (fulfilled, violated, blocked or not verified), note, and reason for corrections |
| beginPost | reference and finished (ISO 8601 timestamp with time zone) for an external run, omitted for Demo |
| simulate | phase of before or post in Demo only |
| add, edit | text, names separated by commas, phase of approval, before or post, need, clauses separated by spaces, plus id and reason for edits |
| delete | id, role (assigned name), reason |
| withdrawDelete | id |
| comment | id, note |

Directory actions `editPerson`, `replaceKey`, `removeKey` and `deletePerson`
use the current profile's `keyid`, `revision` and `status`. For edits send
`name` and `title`. For replacement send the public JSON object as `file`.

Packet kinds are `promise`, `evidence` and `delete`. Codex proposes duties and
screens team evidence. Deterministic code handles key enrollment, reviews,
signing requests, signature verification, history and gates. The agent cannot
sign on a person's behalf without their private key.

## Private deployment and limits

The local server binds only to 127.0.0.1. The hosted preview is restricted
to its owner by Sites sign-in. Its outbound relay uses a separately pinned
machine key, platform service access and an owner ID. It mirrors a compressed
copy of the dashboard and queues actions for the local Python agent.
The agent host must stay online with access to the source document and
Codex. If the host stops, the saved view can be stale. Restart the relay
with fresh Sites service access after a restart or credential expiry. Never
publish this owner-only configuration publicly.

For company use, keep the operator workstation private and exchange request
and decision files internally. For shared network access, deploy behind
corporate SSO and a private network or VPN, enforce membership and roles on
every request, and use a least-privileged document account. This build does
not include a multi-user network gateway. Confirm company approval for
sending the plan and team evidence to Codex and for any hosted storage.
See [OWASP authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)
and [PyNaCl signature verification](https://pynacl.readthedocs.io/en/latest/signing/).

## Earlier document sessions

`uv run python -m examples.dashboard --work "$work"` opens an existing
Google Docs practice workspace with its original review journal. It requires
Node.js 22. The older `--snapshot` option is for offline rehearsals.
Neither writes into the managed board. Use the dashboard agent commands
above for two-way sync. The original document CLI has its own review tokens,
file formats and publication process.

## Testing

Run `uv run pytest tests/google_docs_demo/test_board.py` for request
validation, stale revisions, signed deletions, changed sources and key rotation.
For browser coverage, prepare the repository's `.venv` and use a Python
environment with Playwright and Chromium installed. Run
`python tests/google_docs_demo/dashboard_browser.py` from the repository root.
The test uses an isolated workspace, deterministic document and model fixtures,
the actual HTTP server, browser signing, the offline signer and command-line
key approval and revocation. It creates temporary demo keys unless you pass
the matching fictional kit path as its only argument.
