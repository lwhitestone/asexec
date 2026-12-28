"""Interactive rehearsal for an operator's own fictional plan and signer roster."""

import json

from . import docs, history, records, reviews
from .acceptance import display
from .policy import NO_EXECUTION, RuleError, digest, named_signers, require, roster
from .workflow import completed, observed

REPORT_HELP = "Describe what happened, including the requested details, or explain the problem."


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
    s = app.snapshot
    base = app.work / "files" / records.prefix(s)
    for actor in app.current["requests"]:
        assigned = records.commitments(s, actor) if phase == "pre" else records.due(s, phase, actor)
        pending = [
            pid
            for row in s["register"]
            if (pid := row["id"]) in assigned
            and not (base / records.filename(actor, pid, phase)).exists()
        ]
        if pending and len(pending) == len(assigned):
            sign(app, actor, phase)
        else:
            # A batch decision must never include a duty that already has a signature.
            for pid in pending:
                if not sign(app, actor, phase, promise=pid):
                    break


def draft_result(app, row, notes):
    """Keep one complete answer per promise in this version until the report is frozen."""
    pid = row["id"]
    drafts = app.current.setdefault("drafts", {})
    print(pid, row["commitment"], row["applies"], row["evidence"], sep=" / ")
    proposed = notes.get(pid)
    if proposed:
        print("Unsigned Doc note", json.dumps(proposed, ensure_ascii=False))
        print("Use @doc to include this note. To replace it, edit or clear the note first.")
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
    print(f"Enter a statement, @doc, or @file to copy evidence/{pid}.txt from this work folder.")
    note = history.answer(prompt).strip()
    if note == "@doc":
        require(proposed and proposed["text"], "Add a result note before using @doc")
        require(app.read().result_notes.get(pid) == proposed, "Doc note changed. Review it again.")
        stated, note = records.read_result(proposed["text"])
        require(stated in (None, outcome), f"Review the outcome in {pid}")
    else:
        require(not proposed, f"Use @doc or clear the existing note for {pid} first")
        if note == "@file":
            note = attachment(app.work, pid)
    require(optional or records.has_evidence(note), "Missing evidence")
    entry = [outcome, note] + ([proposed] if proposed else [])
    drafts[pid] = reviews.checked(app.work, "draft result", lambda: entry)
    app.log("drafted result", promise=pid)
    print(f"{pid} saved locally. Still unsigned.")


def attachment(work, pid):
    """Only an explicit operator reply can import a small synthetic text file."""
    path = work / "evidence" / f"{pid}.txt"
    require(
        path.resolve() == path
        and path.parent.parent == work
        and path.is_file()
        and path.stat().st_nlink == 1
        and path.stat().st_size <= 65536,
        f"Provide a regular evidence/{pid}.txt under 64 KiB in this work folder",
    )
    text = path.read_text(encoding="utf-8")
    require(text.strip(), "Empty evidence file")
    return text.strip()


@history.operation
def fulfillments(app, phase, accept=None):
    """Check the actual cells first. Only an explicit request freezes them for signing."""
    s = app.snapshot
    require(named_signers(s) and phase in ("before", "post"), "Select a result stage")
    require(not s["issues"], "Review the register first. " + " ".join(s["issues"]))
    page = app.read()
    due = records.due(s, phase)
    notes = {pid: n for pid, n in page.result_notes.items() if pid in due}
    outcomes, evidence, missing = reviews.checked(
        app.work, "fulfillment cells", lambda: records.inspect_results(s, phase, notes)
    )
    reasons = []
    if not due:
        reasons.append("No results due at this stage")
    if not page.matches(s):
        reasons.append("Plan or promises changed. Sync for review.")
    if not app.current["requests"]:
        reasons.append("Request and sign the promises first")
    name = "preflight.json" if phase == "before" else "results.json"
    path = records.inside(app.work / "files", records.prefix(s) + name)
    if not reasons and not missing:
        app._matches(s, page=page)
        if phase == "before":
            require(not observed(app.work, s), "The practice experiment already started")
        else:
            completed(app.work, s)
        if path.exists() and records.changed_notes(records.load_json(path), notes):
            reasons.append(
                "The report is frozen. Restore the reviewed cells or review a new version."
            )
        if not path.exists() and phase == "before":
            decision = app.check()
            expected = ["Pre-run fulfillment pending"]
            if s.get("signers"):
                expected.append(NO_EXECUTION)
            if decision["reasons"] != expected:
                reasons.extend(decision["reasons"] or ["Check current commitments"])
        if not path.exists() and not reasons:
            for pid in app.evidence_gaps(s, phase, outcomes, evidence):
                missing[pid] = REPORT_HELP
    if missing:
        reasons.append("Complete the Fulfillment column for " + ", ".join(missing))
    token = digest([s, phase, notes]) if not reasons else None
    if accept and token:
        require(accept == token, "Fulfillment changed. Check again before requesting.")
        app.report(
            "author" if "signers" in s else "john",
            phase=phase,
            evidence=evidence,
            doc_notes=notes,
            exceptions={pid: v for pid, v in outcomes.items() if v != "fulfilled"},
            reviewed=page.part(docs.OBS) if phase == "post" else None,
        )
        if app.current.pop("drafts", None):
            app.log("report frozen for signing", phase=phase)
        show_results(app, phase)
    return dict(
        version=s["version"],
        phase=phase,
        due=len(due),
        complete=len(due) - len(missing),
        evidence_complete=bool(due) and not missing,
        missing=missing,
        reasons=reasons,
        can_request=not reasons,
        review=token,
        requested=path.exists() and not reasons,
        signers={
            s["registry"][a]["name"]: sorted(ids)
            for a in s["registry"]
            if (ids := records.due(s, phase, a))
        },
    )


def show_results(app, phase):
    """Publish the frozen report and show any outstanding signatures."""
    app.publish()
    before = phase == "before"
    decision = app.check("pre" if before else "post")
    require(
        decision.get("document_matches") and not decision.get("changed_fulfillments"),
        "Check the current Doc and evidence before signing.",
    )
    display(app, 6 if before else 7, decision, checkpoint=False)


def report(app, phase):
    page = app.read()
    observations = page.part(docs.OBS) if phase == "post" else None
    notes, exceptions, sources = {}, {}, {}
    due = records.due(app.snapshot, phase)
    for row in app.snapshot["register"]:
        pid = row["id"]
        if pid not in due:
            continue
        if pid not in app.current.get("drafts", {}):
            draft_result(app, row, page.result_notes)
        outcome, notes[pid], *source = app.current["drafts"][pid]
        if source:
            sources[pid] = source[0]
        if outcome != "fulfilled":
            exceptions[pid] = outcome
    if page.grid:
        gaps = app.evidence_gaps(app.snapshot, phase, exceptions, notes)
        if gaps:
            raise RuleError(
                f"Review evidence for {', '.join(gaps)}. {REPORT_HELP} "
                f"Use practice --promise {gaps[0]}."
            )
        current = app.read()
        require(current.matches(app.snapshot), "Review the current register")
        additions = {}
        for pid, text in notes.items():
            status = exceptions.get(pid, "fulfilled")
            original = sources.get(pid)
            live = current.result_notes.get(pid)
            if live and records.read_result(live["text"]) == (status, text):
                require(
                    live.get("links") == (original or {}).get("links", []), "Review changed links"
                )
                continue
            require(live == original, f"Review changed Fulfillment for {pid}")
            additions[pid] = "Reported · " + status + ("\n" + text if text and not live else "")
        reviewed = reviews.checked(app.work, "display results", lambda: additions)
        current = current.add_results(app.google, reviewed)
        sources = {pid: current.result_notes[pid] for pid in due}
    app.report(
        "john",
        phase=phase,
        exceptions=exceptions,
        reviewed=observations,
        evidence=notes,
        doc_notes=sources if page.grid else None,
    )
    if app.current.pop("drafts", None):
        app.log("report frozen for signing", phase=phase)


def one_result(app, base, pid):
    s = app.snapshot
    require(app.current["requests"], "Request and sign the promises first")
    if pid in records.due(s, "before"):
        require(not observed(app.work, s), "The practice experiment already started")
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


def run(app):
    """Close automatically when no duty remains. Otherwise show the pending report."""
    actual = app.launch()
    s = app.snapshot
    if not s.get("practice"):
        return actual
    path = records.inside(app.work / "files", records.prefix(s) + "results.json")
    if not records.due(s, "post"):
        if not path.exists():
            report(app, "post")
        show_results(app, "post")
    elif not path.exists():
        decision = app.check("post")
        require(decision.get("report_pending"), "Run finished. Verify post-run records.")
        display(app, 7, decision, checkpoint=False)
    return actual


def guide(app, args, sign, verify):
    start(app, args)
    print(docs.PRACTICE)
    s = app.sync()
    print(docs.badge(s), s["plan"], s["text"], sep="\n")
    if s.get("link_fields") and not app.current.get("review"):
        print("Review changed links in " + ", ".join(s["link_fields"]) + ".")
    print("Practice experiment", s["demo_runtime"]["fixture"], s["demo_runtime"]["input"])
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
            show_results(app, "before")
            collect(app, "before", sign)
        verify(app, "pre", True)
        require(
            history.answer("Type run to start the practice experiment: ").strip() == "run",
            "Paused before launch",
        )
        run(app)
    print(completed(app.work, s))
    if not (base / "results.json").exists():
        report(app, "post")
    if records.due(s, "post"):
        show_results(app, "post")
        collect(app, "post", sign)
    verify(app, "post", True)
    print(app.state["doc_url"])
