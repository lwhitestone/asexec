# Experiment dashboard

Team members can manage a shared register from the browser or from the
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
Choose your name on first use. **Acting as** shows the current name and
lets you switch. The name lasts for this tab. You can claim any name, so
ordinary edits are self-reported. The server also records its OS account
or the private site's account. Neither a typed name nor access to the
dashboard is enough to sign for someone. Administrator commands require
access to the private workspace. Keep that directory and the link private.

## Acting as Administrator

Click **Acting as**, keep your own name, check **Act as Administrator** and
apply. The role is visible in the header, dialogs and audit history. Switching
names clears the checkbox. Reloading returns to standard mode. The private site
checks the workspace owner's account. The local server trusts anyone holding
the private loopback token. Keep it private. Do not expose this server to
a shared network. The checkbox alone is unsuitable for team authentication.

Administrators have all standard workflow controls. They can also withdraw
another person's deletion request, use **Add person** in **People & keys**
and approve pending public keys. Verify the name, title and full key ID directly
with the signer over an independent trusted channel, then use **Approve key**.
An administrator cannot manufacture another person's signature, erase the
audit history through the dashboard or bypass readiness checks.

## Workflow

The organizer has three main actions when teammates supply the evidence.
Anyone with dashboard access can review, edit, approve a request or request
signatures. Each assigned signer must make their own decision. Requests
appear in the dashboard. Share the experiment link internally when needed.
No email is sent. No button launches an experiment.

| Stage | Organizer | Team |
| --- | --- | --- |
| Review plan | **Add plan** with a name, a single-tab Google Docs link and Team or Demo. The agent extracts promises and checks them until three consecutive reviews agree. Review the text, sources, signers, timing and warnings. Choose **Approve & request**. | Check every assigned promise, including duties after the run. Sign or decline it. |
| Before run | Check the status for missing decisions or evidence. | After all promises are signed, enter each required outcome and observation. **Save & request signatures** submits the report. The agent checks team evidence. Assigned signers review and sign. Readiness updates automatically. |
| After run | For an externally authorized, completed run, choose **Record run finished** and enter the run reference and UTC finish time. This freezes pre-run inputs. In Demo choose **Simulate run** instead. | Submit the post-run report and sign it in the same way. Verification runs automatically. Simulated results never count as real post-run completion. |

The highlighted action follows the current state. **More** opens individual
tools and manual verification. If you also supply evidence or sign, those are
additional tasks. **Your requests** lists your assigned items first. Open **All
pending requests** below to see every signer in the current review. Only
your own rows have decision controls. Each starts at Skip. Choose Approve
or Decline and press **Sign selected**. Click any labeled register header
to sort, then click again to reverse it. ID order is numeric.
A signature-only promise needs no separate evidence.

Expand **Source** to compare a promise with the original line or clause.
When editing a promise, type a name or title, press Enter, and type a comma
to choose another signer. Source labels also match words in the plan.

Accepting the register with **Approve & request** appends a versioned snapshot
of duties, signer names, timing and evidence requirements to the linked Doc.
Anyone who can read it can see these details. Check its sharing settings first.
With view-only access, the agent uses a private copy in My Drive. Open **More** then **Plan**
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
browser tab until reload or a change of person. Select one fictional signer at a time.
Choose individual decisions and click **Sign selected**. Only the demo
has a shortcut under **Demo tools**. It requires explicit confirmation
and applies to the current fictional signer alone. The browser signs with Ed25519 and sends decisions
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
4. On a trusted device, select your enrolled name, open your pending requests
   and choose your AsExec private file locally. The browser imports a signing
   key in memory and sends only signed decisions. Switching names or reloading
   clears the key. Use the offline option if you cannot trust the browser.

   For offline signing, the operator exports each request from the signing step and transfers it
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

## Older experiments

Use `uv run python -m examples.dashboard.agent --workspace "$BOARD" upgrade`
to bring saved experiments into the current layout. This reads the source
and preserves the historical decisions, times, evidence and completion flags.
Compare imported labels with the current document before revising.
The three stage buttons review the saved plan and evidence. Use **Start
new revision** to collect fresh signatures. Saving an addition, edit or
deletion request on an imported register also starts a fresh revision.
Canceling leaves the old register intact. The previous register stays in
History and its decisions never authorize a new version. A completed
practice run continues as a demo. A signed deletion still requires review.

## Storage and audit

**Activity** searches and exports actions across experiments. Each managed
change saves server UTC time, account, operator, channel and action together
with the new state. Approval to request signatures and each signed decision
are separate events. Open History for before and after values, signature
receipts, the assigned key, signing time and receipt time. Automatic checks
identify their initiator. Older records retain their original metadata.
The agent records rejected actions without saving the submitted payload.
Navigation and button events are client-reported and best effort. They can
be lost offline. Passive refreshes, typing, hover and requests blocked before
reaching the agent are outside this history.

The authoritative file is `$BOARD/board.json`. One writer at a time replaces
it atomically. The private site also stores a synchronized view and queued
jobs. Keep access restricted to both. A successful retry with the same
operation ID, account, channel and input returns the original run ID without
a second mutation or audit event. A different payload with that ID fails.
A rejected operation needs a new ID. A deliberate new submission has a new ID
and may create a separate experiment, even for the same document.
Google Docs writes use separate revision and readback checks.

For a company rollout, restrict the service to an existing employee group
using [Google sign-in through IAP](https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run).
Record the verified account on the server. Use restricted company Drive
folders and migrate the board to a company-managed database with transactional
audit writes, unique operation IDs, automatic backups and tested restores.
[Point-in-time recovery](https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/configure-pitr)
helps recover mistakes. Export events separately under a company-approved
[retention policy](https://docs.cloud.google.com/storage/docs/bucket-lock).
These are deployment recommendations. The pilot uses a local register, optional Drive backups and
self-reported names. Do not share a writable board through a sync folder.

## Agent commands

Run in the same private workspace. The open browser checks for updates every
three seconds. Close a dialog to see a newer revision. Submitting a stale
revision fails. Each command below reads a new snapshot or writes one action.

```sh
uv run python -m examples.dashboard.agent --workspace "$BOARD" view
uv run python -m examples.dashboard.agent --workspace "$BOARD" do < action.json
uv run python -m examples.dashboard.agent --workspace "$BOARD" packet "$RUN" P1 "Morgan Lee" promise > request.json
```

Use `--operator "Morgan Lee"` before the command to identify who directed
the agent. Otherwise the CLI records the workstation account. For reliable
retries include an `operationId` (one UUID per intended action) in the JSON.
For **Add plan** supply `{"kind":"addPlan","url":"<Google Docs URL>","title":"Alarm test","demo":false}`.
Use `document` followed by `extract` only to split the two actions.
For subsequent actions include the current `run` ID and **run** `revision` from
`view`, for example `{"kind":"extract","run":"<id>","revision":1}`.
Read the returned register before taking another step. Wait for the human's
review at each acceptance or decision.

| kind | Additional fields |
| --- | --- |
| extract, verifyPre, verifyPost | None |
| report | phase (before or post), accept true, entries with id, outcome and note for each missing result. Saves and requests signatures together. |
| activity | description, optional run ID. Records a client-reported interaction without changing the register. |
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

## Private Google Drive backup

Create a new owner-only folder in My Drive. Set `FOLDER_ID` to its ID.
Run this alongside the agent in a persistent user service on the same machine.

```sh
uv run python -m examples.dashboard.archive --workspace "$BOARD" --folder "$FOLDER_ID" --watch
```

The watcher checks once a minute and retries failures. **Activity** shows
the last read-back verification time and links to the folder. A pending
change remains on the agent until the next successful backup. Keep the
agent disk protected. If the host is lost between backups, changes since
the last verified checkpoint can be lost. Omit `--watch` for an immediate
write and verification. The watcher requires the signed-in Drive connector.

Open the most recent dated AsExec file. It lists each experiment, evidence,
signers and history. Earlier imports can lack signer receipts or operator names.
The recovery section contains the complete saved board, compressed and
base64 encoded. It includes public keys and operation IDs. Never enter
secrets in comments or evidence. The program verifies owner-only permissions,
uses a deterministic name, checks every part after writing and refuses to
overwrite changed content. The owner can still alter or delete archives.
For an auditor, provide a separate approved export under company access
controls. Sharing the live archive folder will stop new backups.

To test recovery, supply the board SHA-256 from a trusted saved receipt
(`$BOARD/drive.json`) and each Google Doc ID for that snapshot, in part order.
The command refuses to overwrite an existing directory.

```sh
uv run python -m examples.dashboard.archive --workspace "$HOME/.asexec/restored" \
  --folder "$FOLDER_ID" --sha256 "$CHECKSUM" --restore "$PART_ONE_ID"
```
