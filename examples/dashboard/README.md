# Experiment dashboard

**Setting up a team?** Start with the [authenticated team quickstart](TEAM.md).
One gateway connects the dashboard, Codex, Claude Code and other MCP clients
to the same register. Each participant has an individual credential. Use
[agent controls](TEAM.md#agent-controls) for screen queries and changes.

The local preview and Google Docs workflow below use a separate workspace
with self-reported names. Keep that preview on its original machine.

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
or the private site's account. Personal signatures require the matching private key. Anyone with access can act as a labeled fake person. Administrator commands require
access to the private workspace. Keep that directory and the link private.

## Acting as Administrator

Choose your name first. Click **Acting as**, keep your own name, check **Act as Administrator** and
apply. The role is visible in the header, dialogs and audit history. Switching
names clears the checkbox. Reloading returns to standard mode. The private site
checks the workspace owner's account. The local server trusts anyone holding
the private loopback token. Keep it private. Do not expose this server to
a shared network. The checkbox alone is unsuitable for team authentication.

Administrators have all standard workflow controls. They can also withdraw
another person's deletion request, use **Add person** in **People & keys**
and approve pending public keys. Verify the name, title and full key ID directly
with the signer over an independent trusted channel, then use **Approve key**.
To cover someone, open **All pending requests**, choose **Sign for** beside
the specific assignment, check the promise or evidence, and approve with
your own key. This also works for a deletion request. The decision counts
for that assignment. The row and history identify both people, the
administrator role and time. Administrators cannot decline for others.
A fake administrator can only cover fake people. All checks still apply.

## Workflow

The organizer has three main actions when teammates supply the evidence.
Anyone with dashboard access can review and edit. AsExec requests signatures by itself.
Each request needs its own signed decision. Requests appear in the dashboard. Share the experiment link internally when needed.
No email is sent. No button launches an experiment.

| Stage | Organizer | Team |
| --- | --- | --- |
| Review plan | **Add plan** with a name, a single-tab Google Docs link. The agent extracts promises and checks them until three consecutive reviews agree. Signatures are requested as soon as every promise has a signer with an approved key. Edit any promise that is wrong. | Check every assigned promise, including duties after the run. Sign or decline it. |
| Before run | Check the status for missing decisions or evidence. | After all promises are signed, enter each required outcome and observation. **Save & request signatures** submits the report. The agent checks team evidence. Assigned signers review and sign. Readiness updates automatically. |
| After run | Choose **Record completed run** and say in a few words which run it was and enter the UTC finish time. A run ID or results link is optional. Earlier promises and evidence are locked. | Record the remaining evidence and request signatures. Verification runs automatically. |

Open an experiment. Read the status on the left and click the blue button on the right,
or press **W**. After each approval the next
assignment opens. After the last one, the dashboard opens the evidence
form if needed or shows the updated status and next action. In a window, the primary action stays at the bottom
right. The blue **Sign** button opens your first assignment. Signing always takes a separate
decision. On your own computer you never choose a key file: see [Keys and people](TEAM.md#keys-and-people).
When others need to sign, **See what’s unsigned** lists the people,
promises and request times. **Copy Slack message** gives you a short note saying
what that person must do. Paste it into Slack, or ask an agent that has Slack to send it.
AsExec itself sends nothing.
Once the work is complete, **View final report** shows both sets of checks
and links to **Experiment history**. Imported records open for review. Start a
new revision only when you need new signatures.

Opening your highlighted row or clicking the blue button shows the same
promise and source. Evidence decisions
also show the recorded outcome and observation. **More details** contains
request information, other assignments and the exact signing record.
Use **Approve & sign** or press **A** to sign one item.

The blue button lists your assignments first. Press **Q** to see requests. Your promises stay on top, marked **Yours**, also after you sign. A blue stripe means one still needs you. After sorting by another column, click **Promise signatures** to bring yours back to the top. The
source opens automatically when it fits. A progress message means the decision is still pending.
Choose **Approve & sign** or
**Decline** on one item at a time. Each decision is saved and verified
before the next item opens. **Skip** leaves the request pending. Use
**View all** to jump between your assignments or expand **All pending
requests** to see the team. Reopen your review to resume unfinished work.
Each evidence item includes an **Outcome** and the observation and supporting
material in **Observation and evidence**. For example, record that a siren
reached 92 dB and include the meter log. The signer reviews both together.
Saving a single item requests signatures only on that item.
Click any labeled register header
to sort, then click again to reverse it. ID order is numeric.
A signature-only promise needs no separate evidence.

Expand **Source** to compare a promise with the original line or clause.
When editing a promise, type a name or title, press Enter, and type a comma
to choose another signer. Source labels also match words in the plan.

There is no separate step to request signatures. They go out when a plan is imported, a
promise is added or changed, a missing signer or key is supplied, or evidence is saved.
Changing a promise clears and requests again the signatures of that promise only. The others
keep theirs. If the plan itself changes, everyone signs again. Only a declined item waits for you to edit it or ask again.

Importing and signing never change the linked Doc. To keep a copy there, open the plan and
choose **Save promises to Google Doc**. It appends a versioned snapshot
of duties, signer names, timing and evidence requirements.
Anyone who can read it can see these details. Check its sharing settings first.
With view-only access, the agent uses a private copy in My Drive. Open **Check details** and select **Plan and working copy**
to see the original and the copy. The original plan remains the source for signature verification.
Each version is saved once. Live decisions, evidence and edits
stay in the dashboard.

Green means verified or complete. Amber **No** means work remains.
Gray marks waiting or **Later**. Amber flags a blocker such as a missing key.
Red marks failed checks, declines and destructive controls. Select either
status card to inspect the counts. Only the next action uses a solid blue button.
**Edit** (E) stays beside the signing controls while the promise is editable.
**Cancel** returns to the same assignment. Saving a revised promise requires
fresh signatures and evidence for that promise only. Use **Edit evidence** to
correct just the evidence. The promise itself is locked after the run.
Read the full promise before signing. Its short title helps you find it in the table.
**Auto-sync on** checks for saved changes every three seconds while the
page is visible, pausing during edits. Reloading fetches the current saved
data. Use **Retry sync** after a connection error. The source Doc is checked
at workflow actions, independently of this automatic refresh. The server
can pre-load a plan with outstanding requests. Each signature still checks
the live Google Doc revision after the click. A different or unavailable
revision ID requires a full read. If the check fails, the review stops.
The next assignment opens only after verification and saving finish.

During an action the panel shows the current task and elapsed time. Wait for
the completion message or review the error before continuing.

Press 0 to view the plan or 1–9 to open a step. Select either status card to review evidence or rerun the checks.
On an editable register press **+** (Shift and = on a US keyboard), keypad
**+** or **N** to add a promise. These shortcuts pause while typing in fields.
Use D on Experiments to add a plan, X for Experiments, P for People & keys, arrow keys to move,
Enter to open, and ? for all shortcuts. Click AsExec to return home. Press an underlined letter outside a text field to activate its control.
For a badge such as **J03**, type J, 0 and 3 in order. Dialogs have their
own shortcuts. Use Shift + Q to request signatures for a selected promise.
The arrow beside a field opens its choices even if it already has a value.
Use the arrow keys to move, Enter to select and Escape to dismiss.
Press Enter again to confirm a selected name or choose Apply.
To correct a pending decision, finish or decline the request, then request
again after review. A re-request after a decline reopens that row for all
its signers. Signed negative outcomes need corrected evidence and new signatures.

**Ready to run** requires every promise signature and all required passing,
signed evidence before the run. **Fully complete** also requires a recorded
finish and all required passing, signed evidence after the run. The labels
**Work needed before run** and **Work needed after run** show which stage
still needs attention. The recorded finish moves work to **After run**.
These checks cover the register. People must check the underlying facts.

### Fictional people

A new workspace has ten role-based fictional profiles, including Fake CEO,
Fake CTO and Fake Safety Reviewer. The Playbook roles have distinct keys. They use the same controls as everyone else. Their Ed25519
keys are generated in the private workspace under `fake-signers`.
Choosing a fake person lets the agent sign an individually confirmed request
with that profile's key. Anyone with workspace access can do this. These
signatures cannot establish a human identity. Replacing a fake key requires
the matching local signing file. Private keys stay out of exports and Drive.
Keep a secure local copy if you need to restore fictional signing capability.

Only active fake profiles may submit simulated evidence. The agent marks
all evidence they record as simulated. The same completion rules apply,
and the register identifies simulated evidence. Remove the fake profiles
and reassign outstanding promises before relying on personal signatures.
Previous requests retain their original names in the signed data and history.

### Team

1. Each signer runs `uv run asexec keygen --out my-key` on their own device.
   Alternatively, on a trusted device use **People & keys → Generate key pair**.
   Save both files. The browser creates Ed25519 keys locally in AsExec JSON format.
   Protect the unencrypted private file. Use its filename in place of `my-key`.
   Only the public file belongs in the directory.
   Keep `my-key` private. Share only `my-key.pub` with the operator.
2. The operator can upload their own public file, name and titles in
   **People & keys**. To stage each teammate's file use
   `uv run python -m examples.dashboard.agent --workspace "$BOARD" enroll "Morgan Lee" "Safety lead" Morgan.pub`.
   A name or key upload alone grants no authority.
3. The administrator checks the full key ID with that person over an independent
   trusted channel and runs
   `uv run python -m examples.dashboard.agent --workspace "$BOARD" approveKey "$KEY_ID"`.
   Use `revokeKey` with the same arguments to revoke. A replacement suspends
   the previous key immediately and needs fresh approval. Historical decisions
   remain available. Before recording a run, collect fresh signatures for affected decisions.
   After that point earlier approvals cannot be replaced. An invalidated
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
   **Import signed decisions** and clicks **Verify & submit**.
5. A wrong key, altered decision or stale request fails verification. The
   signature establishes use of the enrolled key. Identity depends on the
   administrator verifying who controls it. The signed time is the signer's
   clock. History also records server receipt time.

### People and keys

Enter one or more comma-separated **Titles**. Each title supports autocomplete. The signed request includes the full list.
Open a person to change their name or titles, replace or revoke a public key,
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

Use **Experiment history** to filter events or export the complete experiment JSON.
**Edited & deleted** shows prior text and reasons. The record contains signer
decisions, requests and timestamps. The workspace owner can change local files.
Use access controls, backups and a separate append-only archive for independent
audit retention. On the team gateway, promises follow a changed Google Doc
[by themselves](TEAM.md#update-a-changed-plan). On this local dashboard choose **Plan →
Update from source** before the run, or paste the same link in **Add plan**. Either way
the promises are drafted again in place and new signatures are requested. An ambiguous
link leaves all experiments unchanged. After recording a run,
restore the exact original source to recheck it. A different plan needs a new run.

## Older experiments

Use `uv run python -m examples.dashboard.agent --workspace "$BOARD" upgrade`
to bring saved experiments into the current layout. This reads the source
and preserves the historical decisions, times, evidence and completion flags.
Compare imported labels with the current document before revising.
Select either status card to review saved promises and evidence. Use **Start
new revision** to collect fresh signatures. Saving an addition, edit or
deletion request on an imported register also starts a fresh revision.
Canceling leaves the old register intact. The previous register stays in
**Experiment history**. Each revision needs fresh signatures. A signed deletion still requires review.

## Storage and audit

**Workspace activity** searches and exports actions across experiments. Each managed
change saves server UTC time, account, operator, channel and action together
with the new state. Approval to request signatures and each signed decision
are separate events. Open Experiment history for before and after values, signature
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

## Draft promises and evidence

Select **Preview draft** beside the experiment name to see proposed wording,
required evidence and simulated examples. Expand **Compare with original**
for the current record. The row and its details use the same title. Expand
**Original promise for signatures** for the binding text. The original wording,
evidence, signed decisions and outstanding requests stay in force.

**People & keys** supplies the eligible signers and titles. Extraction flags
unmatched names for enrollment or explicit reassignment. A similar job title
is insufficient to assign a person. The promise stays unassigned, and a note names the
people who hold that title. Choose the signer under **Next**. A missing or revoked key blocks signing.
For older fictional plans, each experiment maps legacy names to the matching
fictional profile in promises, evidence and source excerpts. Expand **Exact
request** or export the audit record to inspect the original data.

To regenerate an existing draft, the workspace operator runs
`uv run python -m examples.dashboard.agent --workspace "$BOARD" draft "$RUN"`.
The agent checks the linked plan and reads the register, including existing
observations. It uses the [title guidelines](titles.md) and reviews its draft
until three consecutive passes agree. Experiment history keeps the prior titles,
the draft and its review record. Previewing makes no change to the source Doc.
A new register version retires the preview. Use **Edit** to change an actual
promise and request fresh signatures.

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
For a changed linked document send `{"kind":"updateSource","url":"<Google Docs URL>"}`
without a run ID or revision. Use the returned experiment for review.
For **Add plan** supply `{"kind":"addPlan","url":"<Google Docs URL>","title":"Alarm test"}`.
Use `document` followed by `extract` only to split the two actions.
For subsequent actions include the current `run` ID and **run** `revision` from
`view`, for example `{"kind":"extract","run":"<id>","revision":1}`.
Read the returned register before taking another step. Wait for the human's
review at each acceptance or decision.

| kind | Additional fields |
| --- | --- |
| extract, verifyPre, verifyPost | None |
| report | phase (before or post), accept true, entries with id, outcome and note for each missing evidence item. Saves and requests signatures together. |
| activity | description, optional run ID. Records a client-reported interaction without changing the register. |
| request | phase of promise, before or post, and accept true. Only to ask again after a decline. Other requests are automatic. |
| publish | None. Appends the current promises to the linked Doc. |
| decide | decisions array of signed decision objects, or one fakeChoice with id, kind, exact pending payload and explicit decision for the active fake operator |
| result | id, outcome (fulfilled, violated, blocked or not verified), note, and reason for corrections |
| beginPost | reference and finished (ISO 8601 timestamp with time zone) |
| add, edit | text, names separated by commas, phase of approval, before or post, need, clauses separated by spaces, plus id and reason for edits |
| delete | id, role (assigned name), reason |
| withdrawDelete | id |
| comment | id, note |

Directory actions `editPerson`, `replaceKey`, `removeKey` and `deletePerson`
use the current profile's `keyid`, `revision` and `status`. For edits send
`name` and `title`. For replacement send the public JSON object as `file`.

Packet kinds are `promise`, `evidence` and `delete`. Codex proposes duties and
screens team evidence. Deterministic code handles key enrollment, reviews,
signing requests, signature verification, history and gates. Administrator approvals require the administrator’s own key.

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
key approval and revocation. Each test creates temporary fictional keys.

## Private Google Drive backup

Create a new owner-only folder in My Drive. Set `FOLDER_ID` to its ID.
Run this alongside the agent in a persistent user service on the same machine.

```sh
uv run python -m examples.dashboard.archive --workspace "$BOARD" --folder "$FOLDER_ID" --watch
```

The watcher checks once a minute and retries failures. **Workspace activity** shows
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
