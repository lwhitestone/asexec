# Risk Plan Signing

[How it works](HOW_IT_WORKS.md) · [Commands](README.md#run-with-an-agent)

[Connect once](README.md#connect-once). Open this checkout in your agent.
One operator plays everyone. Google Docs, Drive files and AsExec signatures
are real. The claims are fictional. Nothing is sent to coworkers.

## Start with your own Doc

**“Extract the promises from this private Doc. Use only names in the plan.
Leave missing signers unassigned. Show me the register and stop.”**

For a signable register, say **“Use sync --commitments with the names
in this Doc. Show the proposed assignments and stop before acceptance.”**
This uses local fictional keys and leaves execution disabled. See the
[document signing commands](README.md#sign-promises-from-an-existing-document).
For a local arithmetic test, say **“Use practice”** and supply fictional
names before starting. Use one tab. Links are fine.
The agent reads the text in the Doc and never follows those links.

## How to run the demo

Send these prompts to Codex one at a time. Start with the link to your private copy. Keep the same work directory after Step 1. One operator plays all eight fictional roles.

**1. Review.**

> Read examples/google_docs_demo/README.md. Run sync --commitments --destination with my private copy in a fresh private work directory. Show the work path, promises, signers, timing and review notes. Pause before acceptance.

**2. Request.**

> I accept the register and signer assignments we reviewed. Use request --accept with that review token. Show pending decisions and pause before signing.

**3. Sign promises.**

> Show each signer’s promises. Ask which to approve or decline. Record only my decisions, then verify and refresh the register. Pause if any approval is missing, stale or declined.

**4a. Prepare pre-run results.**

> For each row marked Before experiment starts, keep the timing in Fulfillment. Below it, add the outcome on its own line and clearly labeled simulated evidence on the next line. Run fulfillments --phase before. Show me the report and any gaps. Pause before requesting signatures.

**4b. Sign pre-run results.**

> Once I approve the report, request signatures with fulfillments --phase before --accept and the report’s review token. Ask me for each signer’s decisions. Use sign --phase before only for results I confirm. Verify and refresh the register.

**5. Check whether execution is allowed.**

> Run verify --phase pre --update. Show verified commitments, missing or failed checks and the launch decision. Do not launch. If the only blocker is the missing execution policy, continue to Step 6 for the simulation. Resolve any other failures first.

**6. Create and sign simulated post-run results.**

> After checking the approvals and pre-run signatures, create one fictional result for every post-run promise. Label each SIMULATED ONLY — no experiment ran. Show the results and who must sign each one. After approval, use the demo keys to sign each simulated result for every assigned signer. Verify every signature against the original promise and the simulated report. Link the report and signatures in the register. Report counts and any failures separately from real obligations. Leave actual post-run results unsigned and execution blocked.

See the [Step 6 commands](README.md#step-6) for the sample results and verification.

For Step 4, use Fulfilled, Violated, Blocked or Not verified. Describe what the simulated check showed. A link alone is insufficient. Approval-only rows need no second signature.

### If a check fails or the plan changes

- Missing signer. Identify the responsible person in the plan and update the matching row. Run sync and review the changes.
- Changed text. Edits to the plan or these instructions can make signatures stale. Review the new version and request fresh decisions.
- Missing evidence. Correct the entry and check it again before approving the report. A signed failure still blocks launch.
- Unexpected launch approval. Stop and inspect the work directory and selected workflow. Never contact Epoch or run Gemini.

### Optional local run and post-run verification

For a separate example, ask Codex to use a new private directory and run demo --until 6. Review its separate Doc and verify readiness. If ready and you approve, run demo --until 7 once, then verify --phase post. Check the local sum (14), missing records and unmet promises. Keep this example’s signatures separate from the eight-role plan.

## Separate river survey example in three messages

**1. Draft and review**

> Use Risk Plan Signing. Create a private river survey draft. Casey must
> check the tide before departure. Morgan must archive the count after landing.
> Show me the Doc, the promises and the saved work path. Wait for my approval.

Open **Promise register** at the end. Check each duty, signer and timing.
“Run the experiment” adds five integers locally. It never runs the study in the plan.

**2. Request, sign and check**

> I accept this register. Request signatures. Play Casey and Morgan and sign
> their promises. As Casey, report “Tide checked at 08:00” and sign that
> result. Verify readiness and stop before launch.

**Promise signatures** shows who agreed. An approval ends there.
For checks, put the outcome and any required evidence in **Fulfillment**.
The agent checks the report before requesting **Fulfillment signatures**.
If it flags a gap, clarify what happened and check again.

**3. Run and close**

> If still ready, run the experiment once. As Morgan, report “Count 14
> archived in the landing log” and sign that result. Verify closeout and
> show me the Doc.

Expect **14**, **Records accounted for** and **Promises fulfilled**.
Allow several minutes for Google and model calls.

## Change the test

- **Your draft** — Supply a private, single-tab Doc without a register and
  list the fictional signers for practice. Headings are optional. Use the body only.
  Remove page headers, footers, footnotes and embedded objects.
- **One coworker** — Ask “Show me what I need to sign as Casey.” Approve
  or decline one ID or the list. Each promise gets its own signed timestamp.
- **Check signatures** — Ask “Verify signatures against this Doc and refresh
  the register.” Changed wording or link destinations make earlier signatures
  stale. A linked name opens a verified record after a successful refresh.
- **Edit, add or delete** — Update the plan and table together. Ask “Sync
  and show what changed.” Keep the register. A deleted duty still required
  by the plan blocks signing. Restore it or retire it in the plan. Sync,
  review the new version and repeat from message 2.
- **Check progress** — Ask “Verify.” Before launch you get readiness.
  Afterward you see whether all results were signed and which promises were met.
  Ask “Verify and refresh” to update the Doc too.
- **One result** — Tell the agent what happened or type `Fulfilled`
  below the timing in **Fulfillment**. Put the evidence on the next line.
  Ask “Check the results due now. If complete, request signatures and stop.”
  Review the linked report. Then say “As Casey, sign my P1 result.”
- **Changed evidence** — Ask “Verify and refresh.” A changed result
  needs review. The unchanged promise stays signed.
- **Missing result** — Ask “Verify and refresh the Doc.” A deleted link can
  be restored. A missing signed record blocks verification.
- **Resume** — Give the agent the saved work path and ask for pending items.
  Stop on a failed check. A signed failure is still a failure.
- **Quick review** — Ask “Use history and verify the completed run again.
  Walk me through who signed what and what ran in seven short lines.”

[Agent and terminal commands](README.md#run-with-an-agent) ·
[Editing examples](README.md#practice-with-your-own-plan) ·
[History](README.md#inspect-history-offline) · [Rules](SPECIFICATION.md)
