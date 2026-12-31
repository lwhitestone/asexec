# Risk Plan Signing

## Use a shared team register

Start with the [team setup](../dashboard/TEAM.md#five-minute-practice-setup).
One host runs the gateway. Open the private URL with your own access code.
Use **Add plan** to paste the source or [connect an agent](../dashboard/TEAM.md#connect-an-agent)
to extract promises. Open the experiment and follow **Next**. Sign with
your own key. Check **Ready to run** before running anything outside AsExec,
then record the completed run and check **Fully complete**.

The following instructions cover the separate Google Docs preview.

## Use the dashboard

[Connect Google Drive](README.md#connect-once), then run
`uv run python -m examples.dashboard --workspace "$HOME/.asexec/experiments"`.
Open the private link and choose your name. Switch using **Acting as**. Check names and titles in **People & keys**.
The name is self-reported. The agent independently checks signed decisions.
Choose your enrolled name for personal signing. Profiles labeled Fake use workspace keys and record simulated evidence.
Look for **Yours** on rows that need your signature. To approve one request
for another signer, the workspace owner can use **Sign for** under **All
pending requests** in Administrator mode. Your own key signs and the
audit record names both people. For key approval, the private workspace owner can [act as Administrator](../dashboard/README.md#acting-as-administrator).

For an existing experiment, open its row and click anywhere in
**Next** or press **W**. **Status** shows what is complete. **Review & sign** opens your
assignments. **Review pending signatures** shows who still needs to sign.
Use **Send reminders** to notify them inside the dashboard. The main
action stays at the bottom right of each window.

Opening your highlighted row or choosing **Review & sign** shows the same
promise and source. Evidence decisions
also show the recorded outcome and observation. **More details** contains
request information, other assignments and the exact signing record.
Use **Approve & sign** or press **A** to sign one item.

1. **Review plan** — **Add plan** reads a Google Doc and extracts promises.
   Review the source, assignments and sharing settings. **Approve & request signatures**
   adds the register and signer names to the Doc or a private copy if view-only.
2. **Before run** — review each assignment. Choose **Approve & sign**,
   **Decline** or **Skip**. Expand **All pending requests** to see the team.
   Record the outcomes and evidence. Choose **Save & request signatures**.
   **Ready to run** updates automatically. The dashboard never starts a run.
3. **After run** — use **Record completed run** with a reference and finish time.
   Collect the remaining signed evidence. Choose **View final report** when **Fully complete** says Yes. Open
   **Experiment history** to see decisions or **Workspace activity** for actions across experiments.

**Preview draft** shows proposed promises with simulated examples when available.
Open a promise to see its exact text. **Approve & sign** stays beside **Edit**
and **Delete** at the bottom while you scroll.

Press **X** for Experiments and **P** for People & keys. Click AsExec to go home.
Enter multiple titles separated by commas. Select a status card to inspect missing items.

See [team signing and audit storage](../dashboard/README.md#workflow).
The agent and browser share one register.

## Use the document CLI

[How it works](HOW_IT_WORKS.md) · [Commands](README.md#run-with-an-agent)

Use a **private copy** of a fictional Google Doc. Give each duty a named
signer or assign a person to the role. Use one tab. Headings are optional.

[Connect once](README.md#connect-once), start Codex in this checkout and
paste the Doc link. The agent edits that copy. One operator plays all
signers using real local AsExec keys. No one receives a message and no
experiment runs. Google and the model service receive the demo content.

## How to run the demo

Send one message at a time. Keep the same private work directory.

**1. Review the proposed promises**

> Read examples/google_docs_demo/README.md. Use sync --commitments on my
> private Doc in a new private work directory. Show me the path, promises,
> signers, timing and gaps. Wait for my review.

Check for missing or extra duties. Fix unclear assignments before continuing.

**2. Request signatures**

> I accept these promises and signers. Use the review token to request
> signatures. Show who needs to sign and wait.

**3. Sign the promises**

> Show each signer’s promises. Ask which to approve or decline. Sign only
> my confirmed decisions. Verify and refresh the Doc.

Check **Promise signatures**. An approval is complete when everyone required
has signed. Skip step 4 if no results are due before launch.

**4. Record and sign pre-run evidence**

> Check the pre-run Evidence entries. Show what’s missing. Wait before
> requesting signatures.

Keep the timing in **Evidence**. Enter the outcome below it, then any
required evidence on the next line. You can also dictate both to the agent.
Use Fulfilled, Violated, Blocked or Not verified. Label fictional evidence
as simulated. A link alone is insufficient.

> Recheck the entries. Show me the report. After I approve it, request
> signatures. Sign only the results I confirm, then refresh the Doc.

Check **Evidence signatures** separately from the promise signatures.

**5. Verify the register**

> Verify and refresh. Show which promises are signed, which checks passed
> and what’s missing.

Document signing always leaves launch blocked. If the only reason is
“No execution policy is configured for this document,” the document checks
passed. Resolve any other blockers before continuing.

**6. Optional simulation of later results**

Only use this if the plan has post-run duties and you want to demonstrate
successful reporting without running the experiment.

> Follow [Step 6](README.md#step-6). Prepare simulated results for this
> register. Show the observations and signers. Wait for approval before
> signing. Then verify the simulation and show its links separately.

The simulated results do not count as actual results or authorize launch.

## If something changes

- **Edit, add or delete a promise** — Update the plan and register together.
  Ask “Sync and show what changed.” Review the new version before requesting
  fresh signatures. Deleting a row alone does not retire a duty.
- **Change a result** — Ask “Verify and refresh.” Restore the reviewed entry
  or review a new version before signing the correction.
- **Resume** — Give the agent the saved work path and ask “Verify. What’s next?”

For a proposal without signing, use [review only](README.md#review-an-existing-draft).
