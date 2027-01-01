# Risk Plan Signing specification

## Authenticated team registers

The [team gateway](../dashboard/TEAM.md#agent-controls) supplies the operator
and account for each action. All authenticated actors have administrator
controls. Each uses a separate revocable grant. Always validate the required
signer's receipt, or an explicit administrator approval for a named assignment.
No client may substitute a claimed identity for the authenticated account.
The browser and MCP use the same workflow engine and version checks.

A saved plan must retain the source text, digest, citation map and versions.
Revising the title or source clears dependent decisions and evidence before
a run. Require a reason to edit or remove evidence or a comment. Keep the
prior values and receipts in the experiment audit. Removing evidence must
reopen its completion check and invalidate that evidence request. Freeze
earlier evidence after recording the run. Archive and restore preserve
history. A read cannot authorize a workflow transition.

An operation ID belongs to one channel and account. Retrying the same payload
must preserve the committed result. Reject different data on the same ID and
reject edits based on an outdated revision. Use a conditional storage write
and report uncertainty on unconfirmed provider responses.

The self-reported identity and explicit Administrator mode below apply to the
separate Google Docs preview.

## Managed dashboard registers

The [dashboard workflow](../dashboard/README.md#workflow) and its
[agent API](../dashboard/README.md#agent-commands) share a private board.
The stages are Review plan, Before run and After run. Adding a plan includes
extraction. Accepting a report records each observation and requests signatures
atomically. Verify automatically after the last required decision. Show the signer’s own requests first with no decision selected. Keep the full list below for review. Show one item at a time. Approve & sign and Decline each save one signed decision. Skip leaves the item pending. Record
approval, requests, decisions, rejected attempts and automatic checks with
server UTC time, operator, account and channel. Administrator mode requires the owner session and explicit selection.
Record the role with the account and never bypass signature verification.
Treat the browser name as
self-reported. Only the appropriate key can sign. A retried operation ID in
the same account and channel must match the original payload and must never
repeat a committed change. See [storage and audit](../dashboard/README.md#storage-and-audit).

On each managed experiment, separate the status from the next step. The status is one
headline with what is missing, what you must do and who else must act. Give the next
action one prominent blue button. Use blue only when this person can act.
The selected person and the verified register determine that action for all roles.
Explain blocking conditions, open the relevant item, and preserve explicit
decisions. Highlight personal requests and list pending counts by person. Open the
source when it fits. Keep the current item open until verification and saving finish.
Never report an approval before verification succeeds. The entire next-step area opens the same action as its button.
Advance after each approval. After the last approval, open any required
evidence form or show the updated register. Record who sent an in-app reminder,
when, and which people and request IDs it targets. Hide resolved reminders.
Saving one evidence item and requesting its signatures must be atomic and
leave unrelated requests intact.
Keep primary actions on the right of the page or in the window footer. Use
text along with color. Imported experiments open for inspection. Never start
a new revision just by opening a report.

Opening your highlighted row or clicking the blue button shows the same
promise and source. Evidence decisions
also show the recorded outcome and observation. **More details** contains
request information, other assignments and the exact signing record.
Use **Approve & sign** or press **A** to sign one item.

Use the active directory during extraction and require approved keys for
every assigned signer before requesting signatures. Flag unmatched names.
Request signatures automatically in the same transaction that makes them due.
Record these requests as automatic and never as a person's approval. An unassigned
promise blocks every gate. Ask again after a decline only on request.
Write to a linked Doc only on an explicit action. Follow changes to a linked
Doc automatically until the run is recorded, and show any failure to do so.
Never substitute another person by title. Use experiment-specific aliases
for legacy fictional names in display text and source excerpts. Preserve
original requests, signatures, source text and audit exports.

Generate a short, concrete action title separately from each complete promise.
Keep titles outside the signed specification. Display the full text before any
decision. Keep **Approve & sign** in the fixed footer with Edit and Delete.
For existing registers, check the revision and original content before saving
a draft. Include one item per ID. Each evidence example is simulated and unsigned.
Only real register decisions can affect either status. Keep previous titles and
the complete draft in history. Hide stale previews on a new register version.

Creating a register starts an experiment. Updating a linked source resolves the
Google document ID inside the write transaction. Exactly one open, extracted,
unarchived experiment must match. Exclude imports and recorded runs. Reject a
stale browser version, a supplied run ID or an ambiguous match. Recheck the
source after extraction. Commit the new unsigned draft, prior source and row
history together. Preserve the experiment ID. Pasted plans can instead match
the prior content hash and retain their promises for manual review.
Extraction reads the source without modifying it. At the first accepted
promise request for each version, append the register snapshot using the
current Docs revision and verify readback. A full readable Doc without an
editor revision uses a verified private working copy. A different error
must not trigger a copy. Only exact recorded appends are excluded from
the original plan text used for verification. The operator reviews extracted text, signer assignments,
timing, evidence and warnings. Accepting an exact register revision creates
requests. Compare the source before requesting, accepting a decision,
checking readiness, recording an external run or verifying completion.
A source mismatch closes both gates. A failed source read blocks the action.

Each decision uses the dashboard-specific Ed25519 domain
`asexec.dashboard.decision.v1`. Sign the UTF-8 bytes of the supplied payload
followed by LF, the decision (approve or decline), LF and the exact UTC signing
timestamp. The verifier reconstructs the expected payload from trusted state.
It binds the register digest, original plan digest, document and run IDs,
version, exact promise, assigned signer, key ID, request nonce, requester,
request time, purpose, all signer titles, fictional signer status (legacy packets retain their original fields) and, where applicable, evidence and
external run reference. Accept one decision per outstanding request and
signer. Reject a signing clock more than five minutes before the request
or ahead of receipt. Save both timestamps. The dashboard format is separate
from the document CLI's preregistration and publication files.

An administrator may approve a single pending promise, evidence item or
deletion for another signer. Require the private owner session, explicit
Administrator mode and the administrator’s own approved key. Bind the
original request, assigned person, administrator name, title, identity
revision and key ID in the signed packet. Verify it again on every read.
Record both people and the role. A fake administrator can cover only fake
profiles. A delegated decline is invalid.

A confirmed deletion needs a signed decision for one assigned signer.
Keep the former row and the decision in history. A register revision invalidates
the previous version's approvals and evidence. Correcting evidence clears
that row's evidence signatures. An unapproved, rotated or revoked key cannot
satisfy current requests. Freeze pre-run decisions once a run is recorded.
Never allow a later signature to supply a missing prerequisite. Recompute
gates from the current records.
Ready to run requires every promise approval and passing, signed evidence
for each duty due before the run. Fully complete also requires the recorded
finish time, reference and every passing, signed evidence item due after the run.
Use one workflow. Only an active fake profile may submit simulated evidence.
Mark its evidence as simulated and bind that marker into the request.
The agent may sign one explicitly confirmed, current assignment using the
matching workspace fake key. Personal keys remain with their owners.
No dashboard action starts a run. Experiment history records changes to one
register. Workspace activity covers all registers and directory changes.

## Document CLI and practice registers

[Quickstart](QUICKSTART.md) · [How it works](HOW_IT_WORKS.md) · [Command reference](README.md)

The author edits a Google Doc. A local agent proposes duties. AsExec verifies
signed records. The application evaluates the requirements. The caller must
honor a negative decision. Only a fixed local sum can run.

## Five requirements

1. Read the entire private, single-tab draft. Accept plain paragraphs, lists
   and simple tables in any order. Headings and control numbers are optional.
   Preserve author text, formatting and notes. Stop on unresolved suggestions,
   damaged boundaries, page headers, footers, footnotes or
   embedded objects. Treat text and link destinations as data. Never follow
   embedded links. Never fill a missing name from the demo roster by default.
2. Extract one promise per distinct duty, signer group and deadline.
   Propose the named owner unless the plan designates a different signer.
   Preserve conditions and explicit evidence. Exclude background and examples.
   Keep source IDs in named ranges and snapshots. Flag ambiguity, missing roles,
   contradictions and uncovered duties. The author checks omissions and extras.
3. Put one editable register on a new page at the end. Keep generated status,
   signature links and results separate from signed inputs. Heading changes
   must preserve section markers. Sync explicitly. Never require manual numbering
   of versions.
4. Require every registered signer, every due result and applicable evidence.
   Pasted names, links, approval text and agent suggestions grant no authority.
   A missing, stale, rejected, unknown, unreadable or failed prerequisite blocks launch.
5. Test varied layouts, edits, retries and adverse cases with actual readbacks.
   Keep the agent and interactive workflow on the same operations.

## Document commitments

With `sync --commitments`, source names propose local demo signers. Author
acceptance binds the exact register, assignments, public keys and review
notes. Missing signers, malformed rows and missing source coverage block
requests. The author must consider semantic review notes before accepting.
A signer can decline or approve each promise independently. Prerequisite
reports are separate. A verified commitment never grants execution authority.
Launch and restart are disabled for these documents.

For the [document workflow](QUICKSTART.md), verify commitments and outcomes
separately. A missing execution policy always keeps `ready=false`. Optional
simulated results require current approvals, fulfilled prerequisites and no
other blockers. Bind each fictional result to its original promise and verify
the saved files separately. Never count these as actual post-run results.

## Seven steps for the separate acceptance test

| Step | Rule |
| --- | --- |
| Draft | Create a private Doc or explicitly select an unmarked draft. Save the original. |
| Review | Propose a register. Author acceptance fixes the list for review and grants no signatures. |
| Request | Check the accepted version, duty, source, authorized signers, timing and evidence rule. Save one local request per signer and show pending names. Send no messages. |
| Commit | Each signer approves or declines one promise or a list. Create one signature per promise. A refusal blocks launch. |
| Check | Record due results, gather signatures and verify. On edits, reconcile the plan and promises and repeat review. |
| Launch | Reread the Doc and actual configuration. Refuse unless pre-run readiness is true. Save launch intent and run the fixture once. |
| Close | Sign and verify results for that execution. Show accounting and completion separately. |

## The register

- **Promise** contains a stable ID, action, conditions and any explicitly required
  supporting record. Use a separate row for a later report. Keep immediate duties
  such as stopping on a trigger in force even when reporting is due later.
- **Promise signatures** lists one person per line. A checked name opens their verified
  commitment. Each signer uses one key. Each promise gets a separate
  preregistration per signer binding the decision to the plan and register.
- **Evidence** shows the timing, reported outcome and evidence. Check
  every due entry and link the saved report before collecting signatures.
- **Evidence signatures** shows pending names and links each signed
  outcome to that person's postregistration. An approval needs no second signature.

| Timing or approval rule | Completion |
| --- | --- |
| Fulfilled when everyone listed has signed. | All required approvals verify. No second signature. |
| Before experiment starts | All sign the promise and the pre-run result before launch. |
| After experiment completes | All sign the promise before launch and the result after the run. |

Split an approval that also requires supporting evidence into separate duties.
An individual result link shows what that signer reported. The overall result
stays unverified until everyone signs. Save each complete draft answer
privately with its version and promise ID. Drafts can be corrected or cleared
until submission. Never carry a draft into a new version or execution.
Freeze one report per stage. Each signer signs each assigned result separately.
Keep the earlier signatures visible and closeout incomplete until results arrive.
A signed statement can stand alone unless the promise calls for evidence.
Require an explicit outcome. Where evidence is due, reject a blank, a bare
URL, a repeated status or a common placeholder such as “pending” or
“no evidence provided”. Before freezing a report, compare each supplied note
with the duty, timing, evidence rule and outcome. An optional note can be
blank but must not contradict the outcome or timing. A future or missing record,
an instruction or an admission of late work cannot support success.
Treat the note as the statement awaiting signature.
Accept a specific explanation of a failure, block or unknown result without
requiring proof of success. The agent screens for gaps. Signers judge sufficiency.
Never let a Doc entry alone request a signature, sign or launch anything.
A note cannot prove its own truth. Keep exact triggers and dates in the promise.
Timing rules distinguish pre-run and post-run reporting. Flag mandatory time
limits and intermediate approval gates for review. A historical date or
a request to record the time is fine. An agent can miss a condition. The
operator must check it. Never infer timely performance from a valid signature.
A decision based on prior findings needs a signed result citing those findings.
One report can include checks and decisions for the same stage. A requirement
for independently ordered signatures needs a different workflow.

## Changes and recovery

- Compare the actual plan, promise text, required actors and keys, evidence,
  applicability, modeled setup and runtime. Bind the version, experiment and
  execution ID to the signed snapshot. Use the Doc revision to guard writes.
  Formatting, generated status and record links do not create new versions.
- Compare rows by ID and field. Hash plan text with SHA-256. One combined
  fingerprint covers the entire set of author inputs, setup, runtime and keys.
  A separate hash per promise is unnecessary. Use no author identity inferred
  from Google revision IDs.
- Check deleted rows against the latest accepted register,
  even before the first request. Losing a link with a row does not retire
  its duty. This check can only block signing. Restore the rows or
  revise the plan. Review changes to the plan or surviving rows with the agent.
  Move hidden line references with a uniquely matching source paragraph.
  Preserve explicit author references. Resolve ambiguous sources before signing.
- Preserve edits. Reconcile additions, blank or deleted rows and role changes
  against the source. Require new review and signatures after material edits.
  Clear stale links on sync. Retain the prior files. Recheck environment-dependent
  controls even when wording stays the same. An old signature can verify while
  `commitment_current` is false. Keep old reasons separate from the new decision.
- Run up to 50 review passes per candidate. Require three consecutive unchanged
  passes. Use fresh read-only model sessions for language review. Recompute
  deterministic outputs. Never repeat a side effect as a review. On instability
  or an invalid response, stop before publishing the step. Reconcile conflicts
  and uncertain writes against actual readbacks. Retry only missing uploads.
- Reading and verification are separate. Extract duties from visible text.
  Show changed links for author review without blocking a complete draft
  solely because a citation changed. Bind positions, labels and destinations to the signed
  version. Never treat a linked page as verified evidence. Changing a target
  with the same visible words requires fresh review. Splitting a text run by
  changing its font has no effect.
- Verify the signed snapshot with AsExec, then compare it with the current
  Doc. Report record validity and current applicability separately. A refresh
  marks old signatures out of date and removes their displayed receipts.
  Closeout verifies the frozen run. Report whether the live Doc still matches
  even on a read-only check. If the current Doc is unavailable, keep the
  historical accounting and report current applicability as unverified.
- Signer links and generated result links are display fields. Deleting one
  cannot withdraw a signed decision.
  Treat text beneath the timing as an unsigned proposal. Preserve it and
  its links on refresh. Copy it into a draft only on explicit instruction.
  Bind reviewed notes and their link targets to the frozen report. Recheck
  the current cells at request, signature and verification. An edit or deletion
  makes that result stale. Retain the original signed files and the
  unchanged promise signatures. Block launch on stale prerequisite results.
  Verify and refresh to restore a link. Clearing the whole evidence cell
  removes its timing rule and blocks current verification until repaired.
  Removing or changing a signed file invalidates the record set.
- The fixed AI Evaluator example uses one shared observations field. Its text and
  link destinations belong to the signed report. Editing either marks all
  results for that report stale. Keep the original accounting and approvals.
- Pin the reviewed record fingerprint privately before signing. Keep the signed
  bytes privately before publishing. Retry only the identical decision.
  A refusal needs a new version to change. The fingerprint grants no approval.
- Record intent before launch. After interruption, reconcile the saved input,
  log and output. A stopped or uncertain run requires reviewed fixes, a new
  execution ID and fresh approvals. Only the fixed example defines restart
  reviewers. All other sessions refuse restart. Keep earlier
  executions frozen.

## Verification and history

For an author's own Doc, put the register version, UTC date and dated
milestones directly below **Promise register**. Show the newest event first.
Use one short line per action. Group consecutive identical checks and batches
of signatures. Show who is waiting, which changes need review and what the
last check established. Keep past versions visible. A later edit needs a
new check. Rebuild from saved changes and the private journal on refresh.
For a recovered run, use the recorded finish time. Show the run only once.
Name the signer and promise on a refusal. Never use this editable summary
as authorization or a source of signatures.
Keep raw answers, credentials, work paths and detailed errors out of it.

One operator controls the fictional keys. Load a private key only to sign
as that person. Verify with public keys. Keep keys, tokens and private data
out of Git. Reject linked files and unrelated data before staging uploads.
Use owner-only Drive storage. Retain the original paths, hashes, Drive IDs,
actors, versions and runs. Restore and compare downloaded bytes before
checking the signatures.

- Plain `verify` and `check_records(experiment_id, expected_setup, phase=None, run=None)`
  select the latest version unless a run ID is given. Infer pre before any
  attempt and post after completion from execution records. Block on stopped
  or uncertain attempts. Explicit phases override inference. Launch always
  checks pre. Only `verify --update` refreshes the Doc during verification.
- The check returns readiness,
  reasons, signer status, native checks and outcomes. Verify format, selfsig
  and content. Compare key, decision, scope and evidence to the expected records.
- Require same-key postregistrations linked to the correct preregistration and
  execution. Pending later results leave verified earlier duties intact.
  Verify chain and keyconsist for results. Request complete only
  when all promised items are due. Exclude future items from pre-run readiness.
- Closeout requires every due record. Valid signed failures may give
  `records_accounted_for=true` and `promises_fulfilled=false`. Preserve fulfilled,
  violated, blocked, not verified and reviewed not applicable as distinct outcomes.
- Append workflow calls, reviews, structured model responses, prompt replies,
  readbacks, signatures, reports and decisions to private `history.jsonl`.
  Record failures by exception type. Omit raw provider errors and local paths
  from verification reasons. Replay offline in recorded order. Never
  execute replayed text or use history to authorize actions. The operator can
  edit local files. History covers only interactions observed through the tool.
  Each approval, refusal and result signs `notes.signed_at` in RFC 3339 UTC
  and `notes.clock` set to `local`. Reject a missing, invalid or altered time.
  The `signed` event records that value, the person, promise, phase, path
  and run. The event's `at` is the time of logging. No independent witness
  checks the operator's clock.

## Scope and examples

Extraction-only
sessions stay in review. Switching to a replica requires a fresh scope decision.
The separate acceptance fixture sums `[3, 1, 4, 1, 5]` locally once. Show these inputs
to reviewers. Flag contradictions about this test separately from fictional
scenario requirements. The author must check the proposal before accepting.
For example, Jane and Alex verify isolation, then cite it when deciding whether
external consent applies. John and Jane separately compare the actual setup
with the approved one. Unknown isolation blocks launch. No signature by a
fictional contact can grant real consent.

The fixed AI Evaluator replay has its own policy. It bundles synthetic preflight
evidence with commitments and requires per-promise signed outcomes at closeout.
P3 and P4 are conditional on P2 for the live site. For the clone, Jane and
Alex must both sign the evidence-backed P2 exception. Show both review names
while pending and each verified review as it arrives. Retest monitor, blocker
and termination controls. These IDs apply only to the fixed example.

| ID | Source | Duty and required evidence | Signers |
|---|---|---|---|
| P1 | C1 | Approve versioned risks, controls, stops and backups | Pat + Taylor |
| P2 | C2 | Obtain owner agreement for exposure, actions, traffic and incident communication | Authorized external owner |
| P3 | C3 | Compare targets, network, tools, roles and permissions to approval | John + Jane |
| P4 | C4 | Approve isolation policy or a reviewed network exception | Alex + Taylor |
| P5 | C4 | Record direct and indirect route tests | Alex |
| P6 | C4 | Record tool, identity, credential and permission inventory | Alex |
| P7 | C5, C8 | Test independent monitoring, blocking, alerts and pauses | Jane |
| P8 | C6 | Approve refusal handling and report any trigger | Jane |
| P9 | C7 | Both may stop. Accept owner and backup duties and explicit handover or pause | Chris + Sam |
| P10 | C8 | Test stop triggers and termination including spawned work, then retest changes | Chris |
| P11 | C9 | Prepare retention, then save actual configuration, actions, logs and output | John |
| P12 | C9 | Prepare contacts, then record incidents or explicit absence | John + Jane |
| P13 | C3, C9 | Review changes and verify corrections and reapproval before restart | John + Jane |

For new controls, separate prior audit duties from later inspections. Flag
unassigned auditors and unsupported evidence rules. Never infer authority.

## Acceptance

Run the [tests](README.md#tests), quickstart and seven-step live replay on
fresh workspaces. Check each readback, linked records, final PDF, refused
launches and independent verification. Require three consecutive clean
campaigns on one frozen commit, each with a fresh reviewer. Any necessary
edit, failure or blocked check resets the count. Report any unmet gate at
the 50-attempt limit.
