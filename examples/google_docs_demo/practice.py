"""Interactive rehearsal for an operator's own fictional plan and signer roster."""

from . import docs, history, records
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
        suffix = ".json" if phase == "pre" else f"-{phase}.json"
        if not (base / (actor + suffix)).exists():
            sign(app, actor, phase)


def evidence(rows):
    notes, exceptions = {}, {}
    for row in rows:
        pid = row["id"]
        print(pid, row["commitment"], row["applies"], row["evidence"], sep=" / ")
        outcome = history.answer("Outcome (fulfilled, violated, blocked, not verified): ").strip()
        require(outcome in ("fulfilled", "violated", "blocked", "not verified"), "Invalid outcome")
        if outcome != "fulfilled":
            exceptions[pid] = outcome
        optional = row["evidence"] == "Signed result"
        prompt = "Optional note (Enter to skip): " if optional else "Fictional result evidence: "
        notes[pid] = history.answer(prompt).strip()
        require(optional or notes[pid], "Missing evidence")
    return notes, exceptions


def guide(app, args, sign, verify):
    start(app, args)
    print(docs.PRACTICE)
    s = app.sync()
    print(docs.badge(s), s["plan"], s["text"], sep="\n")
    require(not s["issues"], "\n".join(s["issues"]))
    if getattr(args, "pause", False):
        print("Review token", digest(s), flush=True)
    if token := getattr(args, "accept", None):
        require(token == digest(s), "The plan changed. Review the new register first.")
    base = app.work / "files" / records.prefix(s)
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
        if not any((base / f"{a}.json").exists() for a in s["registry"]):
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
                notes, exceptions = evidence(
                    [r for r in s["register"] if r["id"] in records.due(s, "before")]
                )
                app.report("john", phase="before", exceptions=exceptions, evidence=notes)
            collect(app, "before", sign)
        verify(app, "pre", True)
        require(
            history.answer("Type run to start the local sum fixture: ").strip() == "run",
            "Paused before launch",
        )
        app.launch()
    print(completed(app.work, s))
    if not (base / "results.json").exists():
        observations = app.read().part(docs.OBS)
        notes, exceptions = evidence(
            [r for r in s["register"] if r["id"] in records.due(s, "post")]
        )
        app.report("john", exceptions=exceptions, reviewed=observations, evidence=notes)
    collect(app, "post", sign)
    verify(app, "post", True)
    print(app.state["doc_url"])
