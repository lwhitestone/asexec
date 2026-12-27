# Risk Plan Signing

Use a fictional plan. One operator plays the author and each signer. The Doc,
Drive files and AsExec signatures are real. Only a local sum runs.

## Try it in seven steps

1. **Connect once.** Follow [setup](README.md#connect-once). Open the checkout in a terminal.
2. **Start a draft.** Run the command below. Save the printed work path for later.

```sh
work="$(mktemp -d "$HOME/risk-plan.XXXXXXXX")"
echo "$work"
uv run python -m examples.google_docs_demo practice --work "$work" \
  --people "Casey,Morgan" \
  --draft "River survey. Casey must check the tide before departure. Morgan must archive the sample counts after landing."
```

For your own private, single-tab draft, replace `--draft "..."` with
`--destination "DOC_LINK"` and list your fictional signers in `--people`.
Start with no existing register. Headings are optional.

3. **Review the list.** Open the printed link. Check the **Promise register**
   at the end for missing or extra duties, owners, timing and evidence.
   Type `accept` in the terminal to accept the list only.
4. **Request signatures.** Type `request`. Requests stay local. No email goes out.
5. **Sign as each coworker.** Read the listed duties. Type `approve` or
   `decline`. Each person signs their own set. A missing signature or decline blocks launch.
6. **Before launch.** Enter `fulfilled` and “Tide checked at 08:00”.
   As Casey, check the report and type `fulfill` to sign. Wait for a positive
   readiness check. Type `run`. The fixture should return 14.
7. **After the run.** Enter `fulfilled` and “Counts archived”. As Morgan,
   review and type `fulfill`. Check **Records accounted for** and **Promises fulfilled**.

## What do I sign?

Use the terminal prompts. In the Doc, click a name to inspect a signed promise.
Open the signed result and any evidence under **Fulfillment**. Find your promise
ID in the linked report. Typing “signed” in the Doc has no effect.

| Fulfillment | What to do |
| --- | --- |
| Fulfilled when everyone listed has signed. | Approve once. Everyone listed must sign. |
| Before experiment starts | Sign the promise first. Then report and sign the check before launch. |
| After experiment completes | Sign the promise first. Report and sign the outcome after the run. |

One operator enters the proposed outcomes for each stage. Each signer checks
their own entries and signs them together. Supply the evidence requested in
**Promise**. Skip an optional note with Enter. Use `violated`, `blocked` or
`not verified` when appropriate. Signing a failed result records the failure.

For example, on a local replica, Jane and Alex review the isolation results
before deciding whether external consent applies. Record both checks and cite
the isolation evidence in the decision. John and Jane compare the actual setup
with the approved target, permissions and network rules. Each signs their own
results. If evidence is missing, stop. A replica label alone proves nothing.

## Edit, resume or check

Keep the same work directory. Set `work` to the saved path in a new shell.

| Situation | Action |
| --- | --- |
| Paused or interrupted | Repeat `practice` below. Recheck who has signed. |
| Changed a promise, owner, timing or evidence | Edit the Doc. Keep the ID above the action and one signer per line. Reconcile conflicts with the plan. |
| Deleted a duty | Restore it if required. To retire it, revise the plan too and explain the change on review. |
| Added a duty | Add it to the plan and register. Use a fresh ID and source, such as `P3 L1` for line 1. [Example](README.md#practice-with-your-own-plan). |
| Changed the target | Update scope, network rules and affected checks together. Real external access stays blocked. |

After an edit, sync. Review the new version, then repeat steps 3–7.
The tool updates the version automatically. Old signatures stay with the old text.

```sh
uv run python -m examples.google_docs_demo sync --work "$work"
uv run python -m examples.google_docs_demo practice --work "$work"
```

Run these separately as needed. The history command works offline.

```sh
uv run python -m examples.google_docs_demo verify --work "$work" --phase pre
uv run python -m examples.google_docs_demo verify --work "$work" --phase post
uv run python -m examples.google_docs_demo history --work "$work"
uv run python -m examples.google_docs_demo history --work "$work" --event 1
```

If `ready` is false, read `reasons` and stop. For an uncertain or stopped
practice run, preserve the directory and investigate. Practice cannot restart it. A review-only session cannot
launch. For a full practice run, start with a fresh draft and directory.
See [history and recovery](README.md#record-handling) and the
[separate Epoch walkthrough](README.md#play-john-and-the-signers).
