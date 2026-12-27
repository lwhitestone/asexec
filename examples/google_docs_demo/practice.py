"""Interactive rehearsal for an operator's own fictional plan and signer roster."""

import json

from . import docs, history, records, reviews
from .acceptance import display
from .policy import digest, require, roster
from .workflow import completed, observed


def start(app, args):
    state = app.state
    names = [s.strip() for s in args.people.split(",")] if args.people else state.get("people")
    roster(names)
    if state:
        require(names == state.get("people"), "Use the original signer roster or a fresh directory")
        require(not args.destination or state["doc"] == args.destination, "Wrong document")
        require(not args.draft or args.draft == state.get("draft_input"), "Wrong draft")
    else:
        require(bool(args.draft) != bool(args.destination), "Choose --draft or --destination")
        require(args.draft is None or args.draft.strip(), "Empty draft")
    url = app.initialize(
        destination=args.destination,
        parent=args.parent,
        existing=bool(args.destination),
        people=names,
        draft_input=args.draft,
    )
    print(url, flush=True)
    if not app.state.get("stage"):
        page = app.read()
        draft = app.state["draft_input"]
        if not page.text:
            page = page.replace(app.google, [(0, 0, draft)])
        require(page.text == draft, "Review changes to the new draft")
        records.save(app.work / "step-01.json", page.raw, immutable=True)
        app.state.update(stage=1, draft=draft)
        app.log("draft")


def collect(app, phase, sign):
    base = app.work / "files" / records.prefix(app.snapshot)
    for actor in app.current["requests"]:
        if phase != "pre" and not records.due(app.snapshot, phase, actor):
            continue
        assigned = (
            records.commitments(app.snapshot, actor)
            if phase == "pre"
            else records.due(app.snapshot, phase, actor)
        )
        if not all((base / records.filename(actor, pid, phase)).exists() for pid in assigned):
            sign(app, actor, phase)


def draft_result(app, row, notes):
    """Keep one complete answer per promise in this version until the report is frozen."""
    pid = row["id"]
    drafts = app.current.setdefault("drafts", {})
    print(pid, row["commitment"], row["applies"], row["evidence"], sep=" / ")
    proposed = notes.get(pid)
    if proposed:
        print("Unsigned Doc note", json.dumps(proposed, ensure_ascii=False))
        print("To copy this note into the draft, enter @doc at the evidence prompt.")
    if pid in drafts:
        print("Current draft", drafts[pid], "Type clear to remove it.")
    outcome = history.answer("Outcome (fulfilled, violated, blocked, not verified): ").strip()
    if pid in drafts and outcome == "clear":
        del drafts[pid]
        app.log("cleared draft result", promise=pid)
        return
    require(outcome in ("fulfilled", "violated", "blocked", "not verified"), "Invalid outcome")
    optional = row["evidence"] == "Signed result"
    prompt = "Optional note (Enter to skip): " if optional else "Fictional result evidence: "
    note = history.answer(prompt).strip()
    if note == "@doc":
        require(proposed and proposed["text"], "Add a result note before using @doc")
        require(app.read().result_notes.get(pid) == proposed, "Doc note changed. Review it again.")
        note = proposed["text"]
        if proposed["links"]:
            note += " · Unverified links " + json.dumps(proposed["links"], ensure_ascii=False)
    require(optional or note, "Missing evidence")
    drafts[pid] = reviews.checked(app.work, "draft result", lambda: [outcome, note])
    app.log("drafted result", promise=pid)
    print(f"{pid} saved locally. Still unsigned.")


def report(app, phase):
    page = app.read()
    observations = page.part(docs.OBS) if phase == "post" else None
    notes, exceptions = {}, {}
    due = records.due(app.snapshot, phase)
    for row in app.snapshot["register"]:
        pid = row["id"]
        if pid not in due:
            continue
        if pid not in app.current.get("drafts", {}):
            draft_result(app, row, page.result_notes)
        outcome, notes[pid] = app.current["drafts"][pid]
        if outcome != "fulfilled":
            exceptions[pid] = outcome
    app.report("john", phase=phase, exceptions=exceptions, reviewed=observations, evidence=notes)
    if app.current.pop("drafts", None):
        app.log("report frozen for signing", phase=phase)


def one_result(app, base, pid):
    s = app.snapshot
    require(app.current["requests"], "Request and sign the promises first")
    if pid in records.due(s, "before"):
        require(not observed(app.work, s), "The fixture already started")
        records.confirm_commitments(app.work / "files", s)
        path = base / "preflight.json"
    else:
        require(pid in records.due(s, "post"), "Use a listed promise that needs a result")
        completed(app.work, s)
        path = base / "results.json"
    require(not path.exists(), "The report is frozen for signing. Review a correction separately.")
    draft_result(
        app, next(row for row in s["register"] if row["id"] == pid), app.read().result_notes
    )


def guide(app, args, sign, verify):
    start(app, args)
    print(docs.PRACTICE)
    s = app.sync()
    print(docs.badge(s), s["plan"], s["text"], sep="\n")
    print("Actual fixture", s["demo_runtime"]["fixture"], s["demo_runtime"]["input"])
    require(not s["issues"], "\n".join(s["issues"]))
    if getattr(args, "pause", False):
        print("Review token", digest(s), flush=True)
    if token := getattr(args, "accept", None):
        require(token == digest(s), "The plan changed. Review the new register first.")
    base = app.work / "files" / records.prefix(s)
    if pid := getattr(args, "promise", None):
        one_result(app, base, pid)
        return
    if not app.current["requests"]:
        if app.current.get("review") != digest(s):
            require(
                history.answer(
                    "Check promises and signers. Type accept to confirm this list only: "
                ).strip()
                == "accept",
                "Paused. Edit and repeat practice.",
            )
            app.accept("john", digest(s))
        require(
            history.answer("Type request to ask the listed people to sign locally: ").strip()
            == "request",
            "Paused before requests.",
        )
        app.request(s["version"])
    if not observed(app.work, s):
        if not any((app.work / "files" / rel).exists() for rel in records.record_files(s)):
            display(app, 3, checkpoint=False)
        collect(app, "pre", sign)
        if records.due(s, "before"):
            if not (base / "preflight.json").exists():
                app.publish()
                decision = app.check()
                display(app, 6, decision, checkpoint=False)
                require(
                    decision["reasons"] == ["Pre-run fulfillment pending"],
                    " ".join(decision["reasons"]),
                )
                report(app, "before")
            collect(app, "before", sign)
        verify(app, "pre", True)
        require(
            history.answer("Type run to start the local sum fixture: ").strip() == "run",
            "Paused before launch",
        )
        app.launch()
    print(completed(app.work, s))
    if not (base / "results.json").exists():
        report(app, "post")
    collect(app, "post", sign)
    verify(app, "post", True)
    print(app.state["doc_url"])
