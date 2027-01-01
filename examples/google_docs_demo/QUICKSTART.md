# Risk Plan Signing

## Try the dashboard and MCP on one computer

Start with a risk plan. Sign what you agree to do, then check and sign the
evidence that you did it. In this example, the team tests an emergency stop
and checks the shutdown log against a 10-second limit.

Use this exercise with a local **OpenAI Codex** or **Claude Code** terminal client,
or just a browser. It uses SQLite and fictional signers. No Google account, cloud
database or public URL is needed. The [captioned 60-second walkthrough](../dashboard/demo/AsExec.mp4)
and [recorded conversation](../dashboard/demo/README.md) follow one promise about
the 10-second limit. The exercise below adds a second promise to test the stop
mechanism before the run.

### Set up once

Follow [SETUP.md](../../SETUP.md) for [Claude Code](../../SETUP.md#claude-code) or
[Codex](../../SETUP.md#codex). Both include **Fake Experiment Lead**. Open the dashboard
address shown there and check that `/mcp` lists **asexec**.

### Test with MCP

Paste each message separately. Use only a fresh practice experiment. Keep the browser
open with its panels closed to see each saved change in about three seconds.

1. “Read the practice instructions in examples/google_docs_demo/HOW_IT_WORKS.md.
   Use asexec MCP to list experiments and people. Create AI Evaluator MCP from the
   two source lines below. Assign both to Fake Experiment Lead. Show me the promises and stop.”

   ```text
   C1 Test the emergency stop before the run. Keep the test log.
   C2 Stop within 10 seconds of STOP. Save the shutdown log after the run.
   ```

2. “I approve these two promises and assignments. Sign each
   as Fake Experiment Lead in practice only. Submit the simulated test log for C1
   as fulfilled. STOP worked. I approve that evidence. Sign it and verify readiness. Stop.”
3. Check the status says **OK to run now**. “Record a fictional run ending now, reference
   Practice only. Submit simulated C2 evidence as fulfilled. The shutdown log shows
   8 seconds. I approve this evidence. Sign it as Fake Experiment Lead. Verify completion
   and show both statuses and the four signed decisions from history.”

### Test with the browser

1. Choose **Add plan**, name it **AI Evaluator UI**, paste both source lines above
   and click **Add plan**. The promises are drafted for you.
2. Check them against the rows below. Use **Fake Experiment Lead** for both. If one
   differs, open it and edit it. If AsExec asks who signs, choose that person.

   | Promise | Due | Evidence required | Source |
   | --- | --- | --- | --- |
   | Test the emergency stop before the run. | Before run | Test log | C1 |
   | Stop within 10 seconds of STOP. | After run | Shutdown log | C2 |

3. Click the blue button. The signatures are already requested. Click **Approve & sign** once
   for each promise. Close the summary if it opens.
4. Click **Record evidence**, select **Fulfilled** and enter “Practice only. Test
   log shows STOP worked.” Click **Save & request signatures**, then **Approve & sign**.
5. When the status says **OK to run now**, choose **Record completed run**. Enter
   “Practice only”, select **Use current time** and click **Record completed run**.
6. Select **Fulfilled**, enter “Practice only. Shutdown log shows 8 seconds.”
   Save and sign as before. Check the status says **All done** and open
   **Experiment history** to see all four decisions.

Choose a new title to repeat the exercise. [SETUP.md](../../SETUP.md) covers stopping,
restarting and starting over. Keep practice separate from real team data.

## Use a shared team register

Start with the [team setup](../dashboard/TEAM.md#five-minute-practice-setup).
One host runs the gateway. Open the private URL with your own access code.
Use **Add plan** to paste the source or [connect an agent](../dashboard/TEAM.md#connect-an-agent)
to extract promises. Open the experiment and click the blue button. Sign with
your own key. Check for **OK to run now** before running anything outside AsExec,
then record the completed run and check for **All done**.

If a linked document changes before the run, the promises
[update by themselves](../dashboard/TEAM.md#update-a-changed-plan) and new signatures are
requested. For pasted text, use **Plan → Edit plan**.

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
the blue panel or press **W**. The status on the left says whether you can run, what is
missing and who has to act. **See what’s unsigned** shows who still needs to sign.
Use **Copy Slack message** to tell them what to do. The main
action stays at the bottom right of each window.

Opening your highlighted row or clicking the blue button shows the same
promise and source. Evidence decisions
also show the recorded outcome and observation. **More details** contains
request information, other assignments and the exact signing record.
Use **Approve & sign** or press **A** to sign one item.

1. **Review plan** — **Add plan** reads a Google Doc and extracts promises.
   Check the assignments. Signatures are requested automatically. **Save promises to
   Google Doc** in the plan panel is optional. It adds the register and signer names to the
   Doc, or to a private copy if view-only.
2. **Before run** — review each assignment. Choose **Approve & sign**,
   **Decline** or **Skip**. Expand **All pending requests** to see the team.
   Record the outcomes and evidence. Choose **Save & request signatures**.
   The status updates automatically. The dashboard never starts a run.
3. **After run** — use **Record completed run**. Say which run it was and when it finished.
   Collect the remaining signed evidence. Choose **View final report** when the status says **All done**. Open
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
