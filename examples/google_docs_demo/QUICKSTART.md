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

3. **Review.** Open the printed Doc. Check each duty, signer and evidence requirement.
   Type `accept` only if the list is complete. This creates local requests after the next step.
4. **Prepare.** Enter a fictional evidence note for each duty, such as
   “Tide report green” and “Archive prepared”. Type `pass` if ready.
5. **Sign.** As each named coworker, check the request. Type `approve` or `decline`.
   A missing or negative response blocks the run.
6. **Run.** After verification, type `run`. Check the local result is 14.
7. **Close.** For each duty enter `fulfilled`, `violated`, `blocked` or `not verified`
   and a result note. As each signer, type `fulfill` to sign the report, including
   any failures. Check both accounting and fulfillment in the Doc.

**Already have a draft?** Replace `--draft "..."` with `--destination "DOC_LINK"`.
Use a private, single-tab Doc with fictional data. The tool updates that Doc.

**Edit or resume.** Press Enter at review to pause. Edit the plan or the two-line
promise entries in the Doc. Keep the same terminal and run this again.

```sh
uv run python -m examples.google_docs_demo practice --work "$work"
```

A material edit updates the version and requires fresh signatures. Restore any
missing duty. Resolve unclear owners before signing. The rehearsal cannot grant
external consent. [More examples and troubleshooting](README.md#practice-with-your-own-plan).
