# Local experiment dashboard

From the checkout root on Linux, point the dashboard at one or more private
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

## Reading a register

The overview lists the latest proposal and each recorded execution, including
earlier attempts. Register read time is when AsExec recorded the proposal.
Select a run, then a row for the full promise, signers, timestamps and evidence.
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

Select the row, choose **Edit promise** or **Delete promise** and give a reason.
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
