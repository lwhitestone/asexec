"""Optional operator handoff. Never invoked by the HTTP server."""

import argparse
from pathlib import Path

from examples.google_docs_demo import docs, records
from examples.google_docs_demo.google import Google
from examples.google_docs_demo.policy import digest, require
from examples.google_docs_demo.workflow import Workflow, observed

from .__main__ import locked


def proposed(app):
    s = app.snapshot
    require(not observed(app.work, s), "Do not revise a frozen execution")
    changes = records.load_json(app.work / "dashboard-changes.json")
    rows = [p.copy() for p in s["register"]]
    for edit in changes:
        if edit["run"] != s["run"]:
            continue
        row = next(p for p in rows if p["id"] == edit["id"])
        if edit["new"] is None:
            rows.remove(row)
        else:
            row["commitment"] = edit["new"]
    text = docs.register(rows, custom=True)
    require(rows and text != s["text"], "No pending revision or empty register")
    require(docs.parse_register(text, custom=True) == rows, "Review invalid draft")
    return text, digest([s, text])


def apply(app, token):
    text, expected = proposed(app)
    require(token == expected, "Review the latest draft first")
    page = app.read()
    require(page.matches(app.snapshot), "Document changed. Reconcile and sync first.")
    require(not page.result_notes, "Preserve result notes. Reconcile the edits in Docs manually.")
    require(not page.author_links(fields=(docs.REGISTER,)), "Preserve links. Edit in Docs.")
    page.edit(app.google, docs.REGISTER, text)
    require(app.read().inputs() == (app.snapshot["plan"], text), "Read back the Doc before sync")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--confirm", help="Reviewed token. Writes the private Doc.")
    args = parser.parse_args()
    work = args.work.resolve(strict=True)
    with locked(work):
        if not args.confirm:
            text, token = proposed(Workflow(work, None))
            print(text, "\n\nReview token", token)
            return
        with Google() as google:
            apply(Workflow(work, google), args.confirm)
        print("Draft written. Reconcile the plan, sync, review and request new signatures.")


if __name__ == "__main__":
    main()
