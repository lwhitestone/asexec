# AsExec for risk planning: demo

**[Watch it in 30 seconds](demo.mp4)**, made from real screens and replies. Or give it live:

About 15 minutes. A team plans an AI test, signs what each person promises to do, proves it
and closes the record. You switch between the **dashboard** and **Claude** (over MCP). Both
change the same register, so each step shows up in the other within seconds.

This plan is tiny on purpose, with four promises. A real plan may have ten or more. The steps are
the same.

Everyone is fictional and no experiment runs. All evidence here is made up and marked
**SIMULATED**. Never use these messages in a real team register.

## Before you start

1. Set up once with [SETUP.md](../../SETUP.md#claude-code). Later, `bash scripts/claude.sh start`
   is enough.
2. Open **http://127.0.0.1:8788**. Run `bash scripts/claude.sh code`, paste the code and sign in.
   You are **Fake Experiment Lead**.
3. In a terminal, run `bash scripts/claude.sh open`. Type `/mcp` and check **asexec** is connected.
4. Put this plan in a new Google Doc and copy its link. Links need Google Drive connected, see
   [SETUP.md](../../SETUP.md#claude-code). Without it, paste the plan text in step 1 instead.

   ```text
   C1 Before the run, Fake Experiment Lead must test the emergency stop. Keep the test log.
   C2 Before the run, Fake Safety Reviewer must check that monitoring is on. Keep the monitoring check.
   C3 Fake Run Owner must stop the run within 10 seconds of STOP. Save the shutdown log after the run.
   C4 After the run, Fake Experiment Lead and Fake Safety Reviewer must both sign the run report. Keep the run report.
   ```
5. Put the two windows side by side.

Using Codex? Follow [its setup](../../SETUP.md#codex) instead and send Codex the same messages.
Skip step 12, because Codex has no cloud backup.

To repeat the demo, use a new name instead of **Stop test demo** in every step.

## 1. Add the plan · Dashboard

Click **Add plan**. Name it **Stop test demo**. Paste the Google Doc link and click **Add plan**.

Claude drafts the promises, usually in under two minutes. Expect four, and five signatures
requested.

**Say:** “The plan is now a list of promises. Each has a person, a deadline and the proof it needs.”

## 2. Sign your promises · Dashboard

The status says **Don’t run yet**. Click the blue **Sign 2 promises** button. Click
**Approve & sign** on each, then close the window.

Click **See what’s unsigned**. Show **Copy Slack message**, which tells each person what to do.
Close the window.

**Say:** “Nobody can start yet. It shows exactly who we are waiting for.”

## 3. Sign for someone else · Dashboard

Click **See what’s unsigned** again. Under **All pending requests**, click
**Sign for Fake Run Owner**, then **Approve & sign**. Close the window.

**Say:** “An administrator can cover for someone. The history names both people.”

## 4. Sign the rest · Claude

> In Stop test demo, who still needs to sign? Sign the remaining promises for them as practice. I approve. Do not record any evidence.

The dashboard changes by itself. All promises are now signed.

## 5. Record the evidence before the run · Claude

> In Stop test demo, record simulated evidence for every promise due before the run, all fulfilled. The emergency stop test log shows STOP worked in 7 seconds. The monitoring check shows monitoring was on. I approve. Do not sign the evidence.

**Say:** “A promise is not enough. We also need proof, and a signature on that proof.”

## 6. Sign the evidence · Dashboard, then Claude

In the dashboard, click **Sign 1 evidence item**, then **Approve & sign**. Close the window.
Then tell Claude:

> In Stop test demo, sign the remaining evidence for the other signers as practice. I approve.

The status turns green: **OK to run now**.

## 7. Correct a mistake · Claude

> In Stop test demo, the emergency stop test log should say 8 seconds, not 7. Record that evidence again with the reason "Corrected the time". Sign it again as Fake Experiment Lead. Then check the history and tell me if the old evidence and its signature are still there. I approve.

**Say:** “Changing the proof clears its signature, so someone must sign again. The old version
stays in the history.”

Check the status says **OK to run now** again.

## 8. Record the run · Dashboard

Click **Record completed run**. Enter **First practice run, nothing was really run**. Click
**Use current time**, then **Record completed run**.

**Say:** “AsExec does not run the experiment. You run it, then say which run it was. Everything
before the run is now locked.”

## 9. Record and sign the results · Dashboard

The evidence form opens. Otherwise click the blue button. Choose **fulfilled** for both promises
and enter:

- Shutdown log: **Practice log. The run stopped 8 seconds after STOP.**
- Run report: **Practice report. The run matched the plan and had no incidents.**

Click **Save & request signatures**. Click **Approve & sign** for your own item and close the
window.

## 10. Finish · Claude

> In Stop test demo, sign the remaining evidence for the other signers as practice. I approve. Then tell me if everything is complete, and list who signed what from the history.

The status says **All done**.

## 11. Show the record · Dashboard

Click **View final report**, then **Experiment history**. Show the signatures, the corrected
evidence and the signatures made on someone’s behalf.

**Say:** “Anyone can see who promised what, what happened and who signed for it.”

## 12. Back it up · Claude

> Save an AsExec checkpoint.

Claude saves an encrypted copy to your private Artifact and checks it. Wait for
**the checkpoint matches**. See [Back up](../../SETUP.md#back-up).

## If something goes wrong

| You see | Do this |
| --- | --- |
| More or fewer than four promises | Carry on. The button counts will differ. |
| A promise has no signer | Click the blue button and enter the person named in the plan. |
| Claude cannot find asexec | Run `bash scripts/claude.sh status`, then type `/mcp` and reconnect. |
| The sign-in page is back | Sign in again with `bash scripts/claude.sh code`. |

## Extras

- **Change the plan.** Edit the Google Doc. The promises update about a minute after your last
  edit. This clears the signatures.
- **Delete the demo.** Open the experiment and choose **Plan → Delete experiment…**. It moves to the
  **Deleted** list. The record is kept and you can restore it.

Maintainers: `bash tests/google_docs_demo/team_sync/run.sh DEMO --harness claude` rehearses steps
1 to 11 with a real browser and a real Claude in a separate practice register. It reads the plan
and messages from this page.
