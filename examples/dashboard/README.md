# Local experiment dashboard

With Node.js 22 and Python 3.12+ available on Linux, from the checkout root, point the dashboard at one or more private
[Risk Plan Signing](../google_docs_demo/README.md) work directories. Each needs
a saved practice or document commitments register.

```sh
uv run python -m examples.dashboard --work "$work"
uv run python -m examples.dashboard --work "$work" --work "$second_work" --port 8790
```

Open the private link printed by the command. A fresh access token is generated
on each start. Keep the terminal open and stop with Ctrl+C. The browser stores
the token in this tab and removes it from the address bar. The server listens
only on 127.0.0.1. No remote fonts, analytics or external scripts are loaded.

Node runs the same offline editing rules used by the private web preview.
No npm install is required. The dashboard reads only the paths you supply.

## People and public keys

Open **People & keys** or press **P**. Press **U** to upload your AsExec
Ed25519 `.pub` file, full name and title. The directory starts in name order.
Select any column heading to sort, then
select it again to reverse the order. Select a person to inspect their
key ID, download the public file or review replacements. The browser checks
the public file before sending it. The server repeats the format and key ID
checks. Never upload a private signing key.

Each hosted account can add and replace its own entry. People with dashboard
access can read the directory. The local server uses the operator's account
and keeps `dashboard-directory.json` beside the first snapshot or in the
first work directory. Local and hosted changes are separate.

The ten example profiles use fictional keys. Uploaded names and titles are
self-reported. Where a run provides a role, the details show that role first.
Directory display names and keys do not establish identity, authorize signing
or change an experiment's trusted signer registry.

## Keyboard and review

Press **?** for the full list. Use Up and Down to select, Enter to open, Escape
to close and / to search. Use **N** to add a promise, **F** to record an
outcome and evidence, **C** to attach a comment and **R** to request signatures.
Use **Ctrl/Command + Enter** to confirm a form. Hover over evidence or focus
its excerpt to read the full text. Open the promise for the complete record.

Inside a panel, press the underlined letter to use an action. When two
actions start with the same letter, one uses the next available letter.
For repeated actions in Requests or History, use Up and Down to select a row.
Letter shortcuts pause while a text field, file picker or select has focus.
Tab moves to the next control and Escape closes the panel.

The overview lists the most recently read register first. Click a column
heading or focus it and press Enter or Space to sort. Repeat to reverse the
order. Stage follows the workflow, and Promises signed uses the percentage
of promises with all required signatures.

The overview counts each experiment in one stage. The pre-run and post-run
columns remain independent. **Q** lists outstanding requests. In a demo,
choose a signer and sign or decline. Each action records the operator and
the role separately. A single operator can simulate several people. These
decisions do not generate AsExec signatures or send messages.

For a native register, requests and results entered here are drafts. Apply
promise changes, then use the existing AsExec review, report and signature
workflow. Transfer the reviewed observations to the corresponding fulfillment
cells. Confirm them using the normal [signing steps](../google_docs_demo/QUICKSTART.md).
The web server never reads private keys. Refresh after native changes.

Use **H** for history and **X** to export JSON while history is open. Each new
dashboard change includes the run, sequence, time, actor, affected promise,
before and after values and completion checks. A correction supersedes the
previous result and its signatures. Comments leave both checks unchanged.
The signed records, imported register and dashboard journal are separate.
Older imports can lack a requester or an exact signing time. An audit export
contains private register information. Keep it in protected storage.

## Reading a register

The overview lists the latest proposal and each recorded execution, including
earlier attempts. Register read time is when AsExec recorded the proposal.
Select a run to see who signed each promise and each fulfillment. The column
headings show the common UTC date. Signatures from other days show their date
inline. Hover over a name or open the row for full timestamp precision.
Missing times stay unavailable. The request time never replaces a signing time.
Use **History** for the same dated milestones as in the Doc. **Edited & deleted**
shows earlier wording and local revision reasons. Earlier versions may include
changes to timing, evidence, sources or assignments even when wording is identical.

- **Pre-run complete** requires a reviewed register, all promise signatures,
  and successful signed results with required evidence for every pre-run duty.
  Approval-only promises need no second signature.
- **Post-run complete** additionally requires a completed execution and successful
  verified outcomes for every duty, bound to that run. A signed violation,
  pending report or simulated closeout cannot satisfy it.

**Refresh** rereads the local files and verifies the saved records using AsExec.
The dashboard does not contact Google. An unsynced remote edit is invisible.
Use the normal sync and verification workflow before making decisions. These
summaries cannot authorize launch. Document commitments have no execution policy.

For demonstrations, `--snapshot /private/example.json` accepts an illustrative
register in a private directory. It displays reported signatures, never verifies
them, marks later outcomes simulated and keeps post-run completion false. Keep
these files private. A minimal example follows.

```json
{
  "id": "example", "title": "Pump inspection", "version": 1,
  "read": "2026-01-10T12:00:00Z", "checked": "2026-01-10T12:15:00Z",
  "rows": [{
    "id": "P1", "text": "Inspect the pump before starting.", "phase": "before",
    "signers": [{"name": "Ari", "status": "approved", "result": "fulfilled"}],
    "need": "Inspection log", "note": "Demo log 34 records a successful test.",
    "outcome": "fulfilled"
  }]
}
```

## Revising a promise

Choose **Edit** or press Delete and give a reason. Delete creates a request
for a named signer. The promise remains active and completion is blocked.
The requester can withdraw the request. The signer can decline or approve.
In a native workspace, review and sign the specific decision at the terminal
using the assigned signer’s registered local key.

```sh
uv run python -m examples.dashboard.decide --work "$work" P2
```

An approved deletion moves the old row to the bottom and preserves its
evidence and signatures in history. The underlying plan still requires review.
A local demo operator may possess multiple keys. Separate custody of keys and
enforcement of independent human approval are company deployment requirements.

Both checks turn false for the draft. Prior signatures remain historical.
Completed and interrupted runs are frozen. The local journal lives in
`dashboard-changes.json` in the work directory or beside a snapshot as
`*.changes.json`. It is for transparency and provides no signing authority.
A draft cannot change the original run or prevent another operator from using it.

For a saved AsExec workspace, review the proposed register locally first.
The second command writes the reviewed draft to the private Google Doc.
It uses the normal Google connection and requires the token from the first command.

```sh
uv run python -m examples.dashboard.apply --work "$work"
uv run python -m examples.dashboard.apply --work "$work" --confirm "$review_token"
```

If the Doc has changed or the register contains result notes or author links,
reconcile the changes directly in Docs to preserve them. Update the underlying
plan if a duty has changed or been retired. Deleting a row cannot waive a duty.
Follow the [sync and review steps](../google_docs_demo/QUICKSTART.md) for the
new register and fresh signatures, then refresh the dashboard. A snapshot has
no linked signing workspace and cannot be applied.

## Private hosted preview

The private Sites deployment runs the same actions against a copy of the
register. Its worker stores an insert-only sequence of events in D1, with one
sequence per run. Conflicting edits require a refresh. The site owner can
run through demo decisions without access to the machine or signing keys.
The database is separate from the local journal. The application provides
no update or removal endpoint for audit entries. This does not prevent a
database administrator from modifying storage.

The portable worker source and table definition live in `sites/`. Its build
consumes `actions.js`, `directory.js`, rendered `dashboard.html` from `page(hosted=True)` and
an explicitly selected `registers.json` array of private display data. Keep
these generated inputs and the resulting bundle out of GitHub. The hosted
runtime must enforce owner-only access and inject the authenticated identity.
Changing the initial register under an existing journal needs reconciliation.

## Company deployment

Keep this single-user preview off shared networks. For a company service, use
a private subnet and internal HTTPS gateway with no public listener. Restrict
ingress to managed devices through company networking or VPN. Require corporate
SSO with MFA and check experiment membership and viewer, editor or signer rights
on every request. Separate the dashboard from private signing keys. Record edits
and decisions with user identity in an independently protected audit log. Review
the data sent to Docs and any model providers before using company information.

See [NIST SP 800-207](https://csrc.nist.gov/pubs/sp/800/207/final) and the
[OWASP authorization guide](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html).
