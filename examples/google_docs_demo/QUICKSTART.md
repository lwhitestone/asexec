# Risk Plan Signing

Try your own fictional risk plan. One person plays the author and each coworker.
The signatures and Google files are real. Only a local sum runs.

1. **Connect once.** Follow [setup](README.md#connect-once). Open a terminal at the checkout root.
2. **Start.** Change the two names and draft below, or try them as written.

```sh
work="$(mktemp -d)"
uv run python -m examples.google_docs_demo practice --work "$work" \
  --people "Casey,Morgan" \
  --draft "River survey. Casey must check the tide before departure. Morgan must archive the sample counts after landing."
```

3. **Review.** Open the printed link. Check the **Promise register** at the
   end. Confirm every signer and deadline. Type `accept` to accept the list.
4. **Request.** Type `request`. Each listed coworker gets a local request.
   No email goes out. No evidence is due yet.
5. **Sign.** Play each coworker. Read their promises. Type `approve` or
   `decline`. A missing signature or a decline blocks launch.
6. **Before launch.** Enter `fulfilled` and a fictional result such as
   “Tide checked at 08:00”. As Casey, type `fulfill` to sign the result.
   When verification succeeds, type `run`. The local sum should be 14.
7. **After the run.** Enter `fulfilled` and “Counts archived”. As Morgan,
   type `fulfill`. Check **Records accounted for** and **Promises fulfilled**.
   Open signed promises via the names and signed results via **Fulfillment**.

| Promise type | What each signer does |
| --- | --- |
| Approval | Sign once. That signature completes the approval. |
| Before launch | Sign the promise, then sign the result before starting. |
| After run | Sign the promise before starting, then sign the result afterward. |

For an approval, try adding “Casey must approve the plan.” to the draft.
When a signed result alone is enough, press Enter at the optional note prompt.
Report failures as `violated`, `blocked` or `not verified`. Signing a failure
records it accurately and leaves the duty unmet.

**Already have a draft?** Replace `--draft "..."` with `--destination "DOC_LINK"`.
Use a private, single-tab Doc with fictional data and no existing register.
Resume a marked Doc using its original work directory.

### If you edit the plan or a promise

1. Edit the Google Doc. Keep the ID and timing above the action and each signer
   on a separate line. The version updates on sync. No manual renumbering is needed.
2. Ask the agent **“Sync my edits and show what changed before requesting signatures.”**
   Or use the same work directory in your terminal.

```sh
uv run python -m examples.google_docs_demo sync --work "$work"
```

3. Review the new version in the Doc. An old signature still verifies the old
   text. It cannot approve an edit. If a promise now exempts something the plan
   requires, restore the promise or revise the plan to describe the exception.
   Sync again. No one signs automatically.
4. Resume practice. Repeat steps 3–7 for the new version.

```sh
uv run python -m examples.google_docs_demo practice --work "$work"
```

**To check without editing**, ask the agent “Verify the current plan” or run
`uv run python -m examples.google_docs_demo verify --work "$work" --phase pre`.
Use `ready` and `reasons` for the decision. A link alone cannot show that the
signature still covers today's text. The register has no signature count.

The tool reviews each step privately. Three consecutive unchanged reviews are
required before publication. After 50 unsuccessful passes it stops without
publishing the step. You still decide whether to accept and sign.

A material edit updates the version and requires fresh signatures. Restore any
missing duty. Resolve unclear owners before signing. The rehearsal cannot grant
external consent. [More examples and troubleshooting](README.md#practice-with-your-own-plan).
