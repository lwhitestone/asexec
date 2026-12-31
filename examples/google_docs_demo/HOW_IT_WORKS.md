# How Risk Plan Signing works

## When different agents share one team register

The [team gateway](../dashboard/TEAM.md) authenticates each person and agent,
then applies the same workflow rules to changes from the dashboard and MCP.
All authenticated members have administrator controls. The server logs the
account that submits a decision and verifies the key that signed it.
The two can differ. Each dashboard picks up changes when it is idle.
A saved plan keeps the original text. Its promises can come from the connected
agent or be entered by hand. Editing the plan resets earlier approvals.
Removing evidence keeps its original contents in history and clears the
signatures for that evidence. Archiving leaves the register available for review.

The Google Docs preview below uses a separate, self-reported identity.

## The dashboard and the agent

[Review plan, Before run and After run](../dashboard/README.md#workflow) and the
[dashboard agent](../dashboard/README.md#agent-commands) operate on the same
workspace. Each title names an action and the object or trigger that matters.
Open the row for the full promise. **Preview draft** compares alternative
wording and simulated evidence with the original record. Decisions stay with
the exact text reviewed by each signer. The dashboard derives **Next** from that register and the selected
person. A blocker opens the step to resolve it. Otherwise, review your own
assignments or see who still needs to sign. After each decision, the next
assignment opens automatically. After the last approval, the dashboard opens
the evidence form if needed or shows the next action. Click anywhere in
**Next** to continue. While waiting, use **Review pending signatures** to
see who owes which signature and send an in-app reminder.
Administrators use the same flow. **Add plan** extracts the duties using the current directory.
Check names and titles in **People & keys**. Resolve missing people or keys before signing. Anyone with access can approve
and request signatures. Recording the end of an external run opens evidence collection after the run. The final required signatures trigger verification. Workspace activity
distinguishes the self-reported operator from each verified signer.
An administrator can enroll people and verify keys. In **All pending requests**, an administrator can approve a single
assignment using their own key. The record identifies the administrator
and the person they covered. The agent reads the linked plan, proposes duties and checks team
evidence. The operator checks the source passages and approves each request.
Accepting a register appends its promises to the editable plan. A view-only
plan uses a private copy. The dashboard keeps the live status and history. Signers see one assignment at a time. Approve & sign and Decline save individual decisions. Skip leaves an item pending. Other people’s assignments are read-only in standard mode. They review exact requests
on their own devices and return signed decisions. The server verifies the
assigned public key, version and content before updating either completion
indicator. Signed declines and signed failures remain visible. An edited
promise starts a new register version. Evidence entered by a fake person is always marked simulated.
Only active fake profiles can submit simulated evidence. The same checks apply
to every register. Ready to run requires all promise signatures and verified
evidence before the run. Fully complete adds a recorded finish and verified
evidence after the run. Experiment history preserves each version and decision.

Opening your highlighted row or choosing **Review & sign** shows the same
promise and source. Evidence decisions
also show the recorded outcome and observation. **More details** contains
request information, other assignments and the exact signing record.
Use **Approve & sign** or press **A** to sign one item.

## The document CLI

[Quickstart](QUICKSTART.md) · [Commands](README.md#run-with-an-agent) · [Specification](SPECIFICATION.md)

**AsExec is an open-source library that links a signed promise to a signed
report of what happened.** Anyone with the records can check whether the
report belongs to that promise and whether the signed files still match.

**The agent** reads the Google Doc, proposes promises and updates the register.
**The app** checks who must sign, what evidence is due and which requirements
are met. Signing a document never starts or authorizes an experiment.

## What happens at each step?

| [Quickstart](QUICKSTART.md) step | What the agent and app do |
| --- | --- |
| 1. Review | Read the plan and propose one row per duty. Show the source, signer, timing, evidence and any gaps. Nothing is signed. |
| 2. Request | Check the accepted register and create local requests for that version. No emails go out. |
| 3. Sign | Record a separate signed decision for each person and promise. Approval alone is complete once everyone required approves. |
| 4. Report | Check pre-run outcomes and evidence before requesting evidence signatures. Freeze the reviewed report and link each signature to its promise. |
| 5. Verify | Compare the current Doc and setup with the signed version. Check the assigned keys, required signatures, saved files and outcomes. |
| 6. Simulate later results (optional) | Prepare clearly labeled fictional results. After approval, sign and verify them separately. Actual post-run duties stay open. |

## What do the two signatures cover?

Suppose a safety engineer promises to test an emergency stop.

1. **Promise signature** — “I’ll test the stop before launch.” AsExec signs a
   record that identifies the promise, the plan and setup, and what must be
   reported. This is a *preregistration*.
2. **Evidence signature** — “It stopped in two seconds.” The same key signs
   the outcome, a fingerprint of the original promise record and a fingerprint
   of the report containing the evidence. This is a *postregistration*.
   The evidence needs no third signature.

Replacing the report breaks the match. A signed report saying the stop
**failed** can still be authentic. AsExec cannot establish that the test
happened or that the experiment is safe.

## Where does evidence go?

In **Evidence**, keep the timing. Put the outcome on its own line and
the observation below it. For example, a fictional entry might read

> Fulfilled<br>
> Simulated stop test. All tasks stopped within two seconds.

Use **Violated**, **Blocked** or **Not verified** when appropriate.
A signed statement can suffice if the promise requires no supporting note.
When evidence is required, a blank, placeholder or bare link is insufficient.
The agent checks the text against the duty and timing before requesting
signatures. It does not open pasted links. Signers judge whether the claim is true.

## What does “Verify” check?

Ask **“Verify”** to check the latest saved version without changing the Doc.
Ask **“Verify and refresh”** to update the register too.

- **Promises** — `commitments_verified` tells you whether the required
  decisions are current and approved. Check the reasons for any gaps.
- **Results** — Read each outcome separately. A verified signature on a failed
  check still means the check failed.
- **Launch** — `ready` stays false for document signing. No execution policy
  is configured. Other blockers still need attention.

The optional [simulation](README.md#step-6) has its own verifier. It checks
the fictional results against the original promises and saved evidence.
Use that verifier again after a normal refresh to restore simulation links.

## Reading the register

The newest history line shows the last action, UTC time and version checked.
The Doc may have changed since then. Refresh before relying on the display.

Click a name under **Promise signatures** for the decision or **Evidence
signatures** for the result. A name typed into the Doc is never proof.
The [private log](README.md#inspect-history-offline) retains individual actions.

## What if someone edits the Doc?

At the next check the app compares rows by ID and field. A SHA-256 fingerprint
covers the plan above the register. The version also depends on promises,
setup, software, signer keys and author links. Fonts and generated links do
not change the version.

- **Changed plan or promise** — Old signatures still cover the old version.
  Sync, review the changes and request fresh decisions. Restore any deleted
  duty still required by the plan.
- **Changed or deleted result** — The unchanged promise stays signed.
  Restore the reviewed cells or review a new version and sign the revised result.
- **Deleted signature link** — Refresh can restore the link from verified records.

## Where are signatures stored?

The demo stores signed records in private Drive files and keeps local copies.
Private keys stay on the computer. Each signature includes a UTC time from
the local clock. It does not prove that clock was correct.

One operator controls all fictional keys. AsExec verifies which key signed.
A company would need to verify employee identities and match keys to people,
for example through a private directory. AsExec can sign and verify offline.
This demo sends content to Google and the model service. Use fictional data only.

## How long does it take?

Allow several minutes for a small register. Extraction, changes and
evidence notes can require multiple agent calls. Google reads and uploads
also take time. Record checks run locally after retrieval.

For steps using the review loop, three consecutive reviews must accept the
same output. A correction resets the count. After 50 unsuccessful passes,
the app withholds that step’s output. Reviews do not repeat signatures,
Doc writes or runs.
