# How Risk Plan Signing works

[Quickstart](QUICKSTART.md) · [Commands](README.md#run-with-an-agent) · [Specification](SPECIFICATION.md)

In practice you play every signer. Nobody receives a message.
Keep the Doc and private work path.

**Typical time** was **3 min 36 sec** across 16 completed two-person
quickstarts with one duty each. Times below are medians from those runs.
The total includes agent replies
and the final recheck. Larger plans, corrections and slow Google calls
take longer.

## The seven steps

| Step | Ask the agent | What happens | Review | Time |
| --- | --- | --- | --- | ---: |
| 1. Draft | Use this Doc for practice with Casey and Morgan. | Save the original. Create a key per fictional signer. Review-only drafts get no keys. | Check a new copy against its source. | 8 sec |
| 2. Extract | Find promises and flag gaps. | Read paragraphs, lists and tables. Add the register at the end. Leave missing owners unassigned. | Fresh agents check duties, sources, signers, evidence and timing. | 22 sec |
| 3. Request | I accept this register. Request signatures. | Save one local request per signer. Show who still needs to sign. | Check the version, names and assigned promises. | 8 sec |
| 4. Sign | Show Casey’s duties. Then approve or decline. | Sign one or all. Each promise gets its own record. A refusal blocks launch. Pure approvals finish when everyone signs. | Check keys and commitments. Upload and verify records. | 43 sec |
| 5. Verify | Sign the tide reading and check readiness. | Sign prerequisite results with any required evidence. Missing or failed checks block launch. | Verify Drive files and compare the Doc with the signed version. | 41 sec |
| 6. Run | If ready, run once. | Record the attempt. Run only the local sum. Save logs and output **14**. | Recheck the Doc, setup and launch decision. | 21 sec |
| 7. Close | Sign the final report and verify closeout. | Show signed results under **Fulfillment**. A signed failure can be accounted for and still fail the promise. | Verify each result against its signer, commitment and run. | 42 sec |

## How many reviews?

**Steps 1–7 stop after three unchanged checks in a row, up to 50 per output.**
A correction resets the count. If the output never settles, it stays
unpublished. Step 2 and edits that change meaning use fresh agents. Other
checks run locally. Reviews never repeat a signature, Doc edit or launch.

## What do I sign?

**Your name** links to your signed promise. “Sign all” uses one key
and creates a separate record for each promise on this version.

**Fulfillment** is for results. Tell the agent what happened or write a
note below the timing. Include any evidence named in the promise. The
agent collects the team's drafts into one report for that stage. Check
your entries and sign. Each result links to its own signature. If you
supplied a note, the evidence link opens the report. Find your promise ID.
A typed note or pasted link alone cannot complete a check.

**When did I sign?** Ask the agent to verify and show `signed_at`. Each
signature covers its own UTC time, also in the [private history](README.md#inspect-history-offline).
The operator controls the local clock. This cannot prove a deadline was met.

## After an edit

- **“Sync and show what changed.”** The agent rereads the Doc and compares
  rows by ID and field. Keep the register. Deleting a required row blocks
  signing. Restore it or retire the duty in the plan and sync again.
- **“Verify and refresh.”** Mark old signatures stale and restore verified
  links. Review the new version before requesting fresh signatures.
- **“Check the completed run.”** Verify the frozen results and show whether
  the current Doc still matches. Editing the Doc cannot rewrite a past run.

The tool hashes the plan text above the register with SHA-256. One combined
fingerprint covers the plan, promises, setup, runtime, keys and author links.
Changing a link destination counts. Fonts and generated receipt links don’t.
[History](README.md#inspect-history-offline) records what the tool saw.
It cannot identify the editor or prove a signed claim is true.
