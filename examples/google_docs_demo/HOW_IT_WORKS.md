# How Risk Plan Signing works

[Quickstart](QUICKSTART.md) · [Commands](README.md#run-with-an-agent) · [Specification](SPECIFICATION.md)

**AsExec lets you check exactly what someone signed, even after the Doc changes.**
It signs a promise, links the signed result to that promise and checks that
the saved files still match. A verified signature can report a failure.

The **agent** reads and updates the Doc. The **app** checks who must sign,
what is due and whether the experiment can proceed. In practice, one operator
plays all the fictional signers. Signatures prove which key signed a record.
They cannot prove a claim is true or an experiment is safe.

## Seven steps

| Step | What you and the agent do | What AsExec does |
| --- | --- | --- |
| 1. Draft | Start with a private Doc. Choose the practice signers. | Creates a separate key for each signer. Review-only drafts need no keys. |
| 2. Extract | Review the proposed promises, sources, owners and timing. | Nothing is signed. |
| 3. Request | Accept the register. The app checks each duty, signer, timing and evidence rule before listing requests. | No signature yet. Requests stay local. |
| 4. Sign | Each person accepts or declines. A simple approval finishes when everyone signs. | Signs each promise separately against this plan and setup. This is a *preregistration*. |
| 5. Check | Enter results due before launch. Check, request and sign them. A missing or failed check blocks launch. | Links each result to the same key’s promise and the saved report. This is a *postregistration*. |
| 6. Run | The app rereads the Doc and setup. If ready, the practice experiment adds five numbers locally and logs **14**. | Rechecks signatures, links between records and saved file contents. |
| 7. Close | Repeat the result check for this run’s remaining duties. See what was reported and what succeeded. | Verifies each result and checks whether all promised items were accounted for. |

## What does “Verify” check?

The agent runs `verify` in the saved work directory. The app checks the
selected run’s execution files and launch history. It defaults to the latest version.

- **No attempt** — Can the experiment start with this plan and setup?
- **Finished** — Are all results recorded and signed? Which promises were met?
  Missing reports count as incomplete, even immediately after the run.
- **Stopped or uncertain** — Verification fails. Review the attempt before restarting.

Verification never starts the experiment. Only “Verify and refresh” updates the Doc.

## Reading the register

Under **Promise register**, read the newest line first. It says what
happened at that UTC time. The version identifies the register the agent
read. Someone may have edited the Doc since then.

Ask **“Verify and refresh.”** The agent checks the current text and saved
files, then updates the history and signature links. It groups repeated
checks and batches of signatures. **Post-run report pending** means the
experiment finished. Resume with the results. If nothing is due after
the run, practice closes automatically. The
[private log](README.md#inspect-history-offline) keeps individual actions and times.

## Where does evidence go?

In **Fulfillment**, below the timing. Tell the agent what happened or
type `Fulfilled` and put the evidence on the next line. Report failures
honestly. Ask **“Check the results due now. If complete, request signatures.”**

The app checks the live cells before requesting signatures. It blocks
missing outcomes and, when evidence is due, blanks, bare URLs and placeholders.
The agent compares the note with the promise, timing and reported outcome.
If a signed statement alone is enough, you can skip the note.
“Log coming later” or “I checked too late” cannot support success.
“Meter unavailable” can explain a blocked check. Signers judge the
evidence. The agent never opens pasted links.

Click a name under **Promise signatures** for “I agree” or under
**Fulfillment signatures** for “Here’s what happened.” Requesting never signs.

## Where are signatures stored?

Each signature covers the UTC date and time from the operator’s clock.
It can detect a changed timestamp but cannot prove the clock was correct.
The app retrieves signed files from owner-only Drive storage and checks
them against private local copies. Private keys stay on the computer.
Signing opens only that person’s key. Verification uses public keys.

## What if someone edits the Doc?

The app compares rows by ID and field at the next check.

- **Changed plan or promise** — Earlier approvals go stale. Sync, review
  the new version and sign again. Restore deleted duties still in the plan.
- **Changed or deleted result** — That result goes stale. The unchanged
  promise stays signed. Restore the reviewed evidence or review a new version.
- **Deleted signature link** — Refresh restores it from verified files.

The app uses SHA-256 for the plan text above the register. A combined
fingerprint covers that text, promises, setup, software, signer keys and
author links. Font changes and generated links do not change the version.

## How long does it take?

Steps 1–7 check each proposed output until **three reviews in a row**
agree, up to 50. A correction resets the count. Unsettled output stays
unpublished. Fresh agents review extraction, edits and supplied result
notes. The app checks record integrity locally. Reviews never repeat a
signature, edit or experiment.

One live Quickstart showed the register in **35 seconds** and finished
in **8 min 5 sec**, including a final independent check. Across 16 earlier
two-person runs, the median was 3 min 36 sec. Median times for steps 1–7
were 8, 22, 8, 43, 41, 21 and 42 seconds. Allow extra time for larger
registers, evidence review and Google transfers.
