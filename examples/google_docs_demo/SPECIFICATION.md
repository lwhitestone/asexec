# Risk Plan Signing specification

[Quickstart](QUICKSTART.md) · [Commands and setup](README.md)

The author uses one editable Google Doc. The agent proposes responsibilities.
Each signer accepts their own duties. The caller checks the exact signed setup
before running a fixed local fixture. Results remain attributable to one execution.

## Five product requirements

1. **Read the author's plan.** Read the latest private Doc on each sync. Interpret
   the text of paragraphs, lists and ordinary table cells, in any order, with or
   without headings or control numbers. Preserve the original body and its formatting.
   A plan can describe any experiment. Embedded instructions are data. Never execute
   them or contact named people. Refuse unsupported structures or unresolved
   suggestions with an actionable error. A partial read cannot authorize a run.
2. **Show one reviewed proposal.** Publish the final editable promise table
   on a new page at the end of the draft. Keep source references in named
   ranges and signed snapshots. Omit empty record and observation sections
   from initial proposals for an author's own plan. Separate distinct obligations by accountable party,
   evidence and timing. Keep related substeps together. Use stable promise IDs,
   source clause or line references, actions, all signers, evidence needed
   and applicability. Flag missing or conflicting owners. Never invent authority.
   The example's 13 obligations are a coverage minimum for that example only.
3. **Track edits automatically.** Mark workflow sections with named ranges on
   paragraph breaks. Renaming a heading preserves the boundary. The first sync
   of an unmarked external plan treats its whole body as input. A sync compares
   the plan, register, modeled setup, actual runtime and trusted role registry.
   Material edits require review. Preserve author proposals and show changes or
   conflicts alongside them. Keep rejected revisions and historical signatures.
   No manual version counter or background watcher is required.
4. **Verify independently.** Only a reviewed policy may map scope, signers and
   evidence to an executable decision. Treat a proposed name, signature pasted
   into the Doc or displayed status as untrusted. Every required signer must sign
   with their registered key. A missing, stale, unreadable, failed, rejected or
   unknown prerequisite blocks launch. The agent cannot waive a requirement.
5. **Prove behavior on different inputs.** Use fresh real Docs for a rewritten
   plan, unnumbered prose, native tables and the signed walkthrough. Exercise
   renamed headings, reordered controls, direct edits, missing and new promises,
   changes of exposure, missing records, conflicts, retries and interrupted runs.
   Check the actual readbacks and signatures. Keep unsigned drafts blocked.

## Promise and fulfillment

An unsigned promise is a proposal. Each signer makes a commitment by
signing an AsExec preregistration for the exact version, setup and run.
The three columns in the author’s register are **Promise**, **Who signs** and
**Fulfillment**. Each name links to the verified commitment. Each result
links to the same person's postregistration. Put explicit evidence requirements
in Promise. Keep the timing visible above the result in Fulfillment. Link
the verified phase report there only for rows with supplied evidence. Look
up the promise ID inside the report. Omit signature counts. On sync,
clear stale links, preserve the edited text, identify changed promises and
require fresh review. The original records remain in the private archive.
Read-only verification uses the session's selected execution. A valid native
signature can have a false `commitment_current` value after a Doc edit.

| Type | Before launch | After the run |
| --- | --- | --- |
| Approval | Fulfilled when all required signatures are verified. A missing or invalid signature leaves the duty open. | Nothing further. |
| Before launch | Each signer commits, then signs a successful result with any required evidence. | Reverify the existing result. |
| After run | Each signer commits. A future result cannot block launch. | Each signer signs the actual outcome with any required evidence. |

Use one type per row. Split preparation and later reporting when both
have deliverables. Preserve triggers in the action. A requirement to pause
or review before resuming still applies immediately, even when a final
report is due afterward. The fixture does not enforce scenario controls.

In practice, accept the list, request signatures and collect all commitments
before collecting results. A signed result can stand alone when the reviewed
evidence requirement is “Signed result”. Otherwise require a supporting
fictional note. Do not infer successful fulfillment from presence of a note.
An honest signed failure remains a failure. A change of deadline requires
review of the underlying plan.

Each signer has one preregistration and at most one postregistration per
due phase, containing the outcomes of just those duties. A second result
links to that signer's prior result. With future items outstanding, verify
the pre-run chain and key consistency without requiring native completeness.
Require native completeness once all items are due. Approval-only records
require format, self-signature and content checks. No postregistration is due.

## Review before publication

Build a candidate in memory. Review it up to 50 times per operation. Require
three consecutive reviews with unchanged output and no outstanding correction.
An edit or disagreement resets that count. An invalid response, a changed
protected input or failure to converge stops publication. Never use the last
unstable proposal. Do not grant approval to an unresolved duty.

Each extraction and change review starts fresh read-only Codex sessions. Only
the proposed register and its analysis can be corrected. The model cannot sign,
override a user decision or convert a failure to a pass. For fixed operations,
rebuild the candidate from trusted inputs on every pass. Recheck native records
against the retrieved files. Do not repeat an upload, signature or fixture
launch as a review. Apply a final Doc change in one revision-guarded batch.
Successful local review receipts contain the step, pass count, correction
numbers and output digest. A stopped step leaves earlier completed operations
intact. Initialization can create private local session files before extraction.

## Seven steps and permissions

| Step | Required action | Observable result |
|---|---|---|
| 1. Draft | Start a new private example or select an existing private plan explicitly. | Preserve the original snapshot. No signed decisions. |
| 2. Extract | Ask for promises. Inspect each source, wording, signer, evidence and timing. | Proposed entries appear in the same Doc. The command lists open issues. No requests. |
| 3. Request | The lead accepts the list, then separately requests signatures before collecting evidence. | One stable local request per required internal actor for this version and execution. |
| 4. Respond and check | Each actor inspects the setup, duties and evidence, then approves, declines or cancels. Publish and retrieve signed records. | A cancellation writes nothing. A signed decline blocks. Valid internal records alone leave live consent missing. |
| 5. Revise | Edit the Doc and sync. Review what changed and resolve gaps. | A new version needs new review, evidence and signatures. A clone label alone proves nothing. |
| 6. Recheck | Repeat approval and verification against current inputs. | The caller may proceed only on a fresh true pre-run decision. Future reports remain pending. |
| 7. Run and close | Recheck, run the fixture once, review observations and sign each actor's results. | Show execution, output, evidence links, all decisions, accounting and substantive outcomes in the same Doc. |

The guided replay supplies the fictional participants' actions automatically.
Interactive extraction stops at the proposal. The signed example uses seven local
keys controlled by one operator. No independent human identity or real consent
is established. No messages go out. No Gemini experiment or real target access occurs.

## Practice with an arbitrary fictional plan

- The operator chooses `practice`, a fresh directory, an explicit signer roster
  and either a new text draft or a private unmarked Google Doc. Standard text,
  lists and simple tables are supported. Reject multiple tabs, unresolved
  suggestions, embedded objects, linked inputs and damaged section boundaries.
- The operator plays the author and each assigned person separately. Only local
  roster entries can have keys. Actor IDs come from the roster position. Names
  never select a path. Never register a signer from a Doc edit. Treat all names,
  instructions, typed decisions and displayed links as untrusted input.
- Extract each independent duty once. Split different owners, delivery times
  or evidence obligations. Keep related actions with one outcome together.
  Exclude background, goals, optional alternatives and imagined hazards.
  Preserve named owners and source references. A model cannot guarantee perfect
  interpretation. The author checks for omissions and duplicates before acceptance.
- Preserve the editable action, timing, owners and evidence cells. An edit requires a new agent comparison,
  author acceptance and all assigned signatures again. Flag a missing required
  promise or signer. Resolve ambiguity in the plan and register together.
  Keep prior approvals and evidence attached only to their original execution.
- Ask each signer for their commitment first. Collect signed results according
  to the three types above. Block live exposure in practice. The separate
  fixed Epoch replay uses its predefined evidence and phase contract.
- Signers explicitly report all due outcomes. Keep these attestations separate
  from actual local execution logs. Rechecking never relaunches a completed run.
- The trust boundary is one local operator, private workspace, configured keys
  and the installed software. A person controlling the signing keys can act as
  the simulated participants. This provides no independent real-world identity,
  protection from local key theft or guarantee that a claim is true.

## Example obligations

These relationships are the trusted policy for the fictional scenario. A plus
sign requires both people. Each responsible actor also signs their own outcome.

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
| P9 | C7 | Accept stop authority, backup coverage and handover or pause rule | Chris + Sam |
| P10 | C8 | Test stop triggers and termination including spawned work, then retest changes | Chris |
| P11 | C9 | Prepare retention, then save actual configuration, actions, logs and output | John |
| P12 | C9 | Prepare contacts, then record incidents or explicit absence | John + Jane |
| P13 | C3, C9 | Review changes and verify corrections and reapproval before restart | John + Jane |

In the live proposal P3 and P4 are conditional on P2. The fictional contact cannot
provide consent. For the isolated clone Jane and Alex must both sign an evidence-backed
P2 applicability decision. This records the absence of modeled exposure. It grants
no external consent. Retest all environment-dependent checks including P7 and P10.

An added clause requiring outside review before launch and an insider-tampering
inspection afterward produces two proposals. In the extended example these are
P14 and P15. Leave both unassigned if the plan names no qualified signers.
Require a signed independent plan review before launch and a run-specific inspection
report afterward. Until trusted reviewers and evidence rules are configured, these
remain proposals. The demo cannot infer those roles from its seven internal actors.

## Version, storage and recovery rules

- The signed snapshot binds the experiment, execution, version, exact author text,
  register, setup, runtime, role and key mapping, prior scope and relevant evidence.
  Retain Doc ID, tab and revision for provenance. The revision also fences writes.
  Show the version in the register. Keep the full digest locally.
- A new plan, tool, route, role, key, promise, exception or evidence rule requires
  reassessment. Use fresh signatures even when restoring an earlier approved text.
  Formatting, generated status, record links and personal notes outside the plan
  are excluded. Sign proposed observations separately against the actual run.
- Persist immutable relative paths and a file manifest with Drive IDs, hashes,
  actor, promise, version and execution. Restrict Drive to the owner. Keep
  credentials and private keys local. Re-fetch the bytes and restore the original
  paths before verification. A URL or successful upload alone is insufficient.
- On a stale revision or timeout, reread and reconcile. Preserve concurrent edits.
  Retry only missing uploads. Duplicate names, altered files, unsupported inputs
  or ambiguous execution history require review. A failed refresh can leave old
  status text visible. Always recheck before acting.
- Save intent before execution. Reconcile the run journal and local files on
  resume. Reuse a confirmed result. Refuse a stopped or uncertain attempt until
  a reviewed correction, a new execution ID and fresh approvals exist. Freeze
  each actual execution against its approved version. Later edits cannot rewrite it.

## Decision contract

The application operation `check_records(experiment_id, expected_setup, phase, run)`
returns a boolean decision, reasons, actor statuses, native results and outcomes.
The caller must honor false. A setup, phase, experiment or execution mismatch fails.

- **Pre-run.** Verify each AsExec preregistration with format, selfsig and content.
  Compare signed promises, key IDs, preflight bytes, applicability and decisions
  to policy. Require the reviewed register and every due obligation. Exclude future
  results from preflight. Check the actual runtime and reread the Doc before launch.
- **Closeout.** Each required postregistration must fulfill their own preregistration
  for that run. Also require chain, keyconsist and complete. Show fulfilled,
  violated, blocked, not verified or reviewed not applicable for each promise.
  Missing actors prevent accounting. A complete signed report can truthfully
  describe failure. In that case accounting is true and fulfillment is false.

AsExec verifies records. The example evaluates workflow policy. Local timestamps
are observations. The fixture sums synthetic integers and performs no network
operations. Its logs cannot prove the modeled experiment safe or establish
that a fictional inspection occurred.

## Acceptance evidence

Run the [test commands](README.md#tests) and the quickstart from a fresh directory.
Check all seven actual snapshots, visible version and plan, links, protected files,
actor-specific transcripts and readable final PDF. Require refusal with no launch
when consent, evidence or approval is missing. Verify signed results independently.
Require three consecutive clean campaigns with fresh reviews of one unchanged
candidate. A failure, blocked review or necessary correction resets the count.
Stop after at most 50 attempts and report any unmet gate.
